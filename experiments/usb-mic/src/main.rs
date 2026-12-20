//! Private Windows hardware test. Keep stdin open for the life of the mic.
//! Test VID/PID 1209:0002 is shared, NOT unique. Do not redistribute devices
//! or binaries using these test IDs. https://pid.codes/1209/0002/
mod audio;
#[cfg(test)]
mod capture_tests;
mod guard;
use audio::{Audio, BYTES};
use guard::Guard;
use std::io::{self, Read, Write};
use std::os::windows::process::CommandExt;
use std::path::PathBuf;
use std::process::Command;
use std::sync::{mpsc, Arc};
use std::thread;
use std::time::{Duration, Instant};
use usbip_audio::{
    uac2::{Uac2Config, Uac2Device},
    MonotonicClock, Server,
};
use windows_sys::Win32::{
    Foundation::{GetLastError, ERROR_ALREADY_EXISTS},
    System::Threading::{
        CreateMutexW, GetCurrentProcess, ProcessPowerThrottling, SetProcessInformation,
        PROCESS_POWER_THROTTLING_CURRENT_VERSION, PROCESS_POWER_THROTTLING_IGNORE_TIMER_RESOLUTION,
        PROCESS_POWER_THROTTLING_STATE,
    },
};

const BUS: &str = "1-1";
const HIDDEN: u32 = 0x08000000;

// usbip-audio asks for a 1 ms timer in Server::start. When the receiver
// is hidden, Windows 11 can coalesce those waits into ~15.6 ms ticks.
// Keep the request effective only in this short-lived USB process.
fn honor_audio_timer() -> io::Result<()> {
    let policy = PROCESS_POWER_THROTTLING_STATE {
        Version: PROCESS_POWER_THROTTLING_CURRENT_VERSION,
        ControlMask: PROCESS_POWER_THROTTLING_IGNORE_TIMER_RESOLUTION,
        StateMask: 0,
    };
    // SAFETY: the pseudo-handle is our own process. The initialized Win32
    // structure remains valid for the duration of this synchronous call.
    let ok = unsafe {
        SetProcessInformation(
            GetCurrentProcess(),
            ProcessPowerThrottling,
            std::ptr::from_ref(&policy).cast(),
            size_of_val(&policy) as u32,
        )
    };
    if ok == 0 {
        return Err(io::Error::last_os_error());
    }
    Ok(())
}

fn config() -> Uac2Config {
    Uac2Config {
        vendor_id: 0x1209,
        product_id: 0x0002,
        bcd_device: 0x0101,
        manufacturer: "AirMic".into(),
        product: "AirMic Studio".into(),
        serial: "AirMicStudioP32".into(),
        sample_rate: audio::RATE,
        playback_channels: 0,
        capture_channels: audio::CHANNELS,
        playback_name: None,
        capture_name: Some("AirMic Studio".into()),
        capture_connector: false,
    }
}

fn main() -> Result<(), String> {
    let name: Vec<u16> = "Global\\AirMic-Test-USB-1209-0002\0"
        .encode_utf16()
        .collect();
    // Process lifetime lock. Windows releases the handle even if the helper crashes.
    let lock = unsafe { CreateMutexW(std::ptr::null(), 0, name.as_ptr()) };
    if lock.is_null() || unsafe { GetLastError() } == ERROR_ALREADY_EXISTS {
        return Err(
            "Another AirMic USB helper is already active or the lock is unavailable".into(),
        );
    }
    let base = std::env::var_os("ProgramW6432")
        .or_else(|| std::env::var_os("ProgramFiles"))
        .ok_or("Missing Program Files")?;
    let cli = PathBuf::from(base).join("USBip").join("usbip.exe");
    if !cli.is_file() {
        return Err("Install the signed usbip-win2 client first".into());
    }
    let low_latency = std::env::args_os()
        .skip(1)
        .any(|arg| arg == "--low-latency");
    let audio = Arc::new(Audio::new(low_latency));
    if let Err(error) = honor_audio_timer() {
        // Older Windows builds may not support the timer policy.
        eprintln!("USB timer policy unavailable: {error}");
    }
    let server = Server::start(0, Arc::new(MonotonicClock::new())).map_err(|e| e.to_string())?;
    let device = Arc::new(Guard::new(
        Uac2Device::new(config(), audio.clone())?,
        server.port(),
    )?);
    server.add(BUS, device.clone());
    let res = Command::new(&cli)
        .creation_flags(HIDDEN)
        .args([
            "--tcp-port",
            &server.port().to_string(),
            "attach",
            "--remote",
            "127.0.0.1",
            "--bus-id",
            BUS,
            "--once",
            "--terse",
        ])
        .output()
        .map_err(|e| e.to_string())?;
    if !res.status.success() {
        return Err(format!(
            "USB/IP attach failed: {}{}",
            String::from_utf8_lossy(&res.stdout),
            String::from_utf8_lossy(&res.stderr)
        ));
    }
    let port = String::from_utf8_lossy(&res.stdout)
        .trim()
        .parse::<u8>()
        .map_err(|_| "No valid USB port")?;
    let begin = Instant::now();
    while device.worker.get().is_none() {
        if begin.elapsed() > Duration::from_secs(8) {
            return Err(format!(
                "Windows did not enumerate our device. Peer check: {:?}",
                guard::owners(server.port())
            ));
        }
        thread::sleep(Duration::from_millis(40));
    }
    // Older receivers must reject a Studio helper before writing PCM16.
    println!("READY {port} F32LE2/2");
    io::stdout().flush().map_err(|e| e.to_string())?;
    let (done, rx) = mpsc::channel();
    let stats = audio.clone();
    let diagnostics = std::env::var_os("AIRMIC_USB_STATS").is_some();
    thread::spawn(move || {
        let mut input = io::stdin().lock();
        let mut packet = [0; BYTES + 1];
        while input.read_exact(&mut packet).is_ok() {
            match packet[0] {
                b'F' => audio.push(packet[1..].try_into().unwrap()),
                b'R' => audio.flush(),
                _ => break,
            }
        }
        audio.flush();
        let _ = done.send(());
    });
    let outcome = loop {
        match rx.recv_timeout(Duration::from_secs(1)) {
            Ok(()) => break Ok(()),
            Err(mpsc::RecvTimeoutError::Disconnected) => break Err("Audio feed failed".into()),
            Err(mpsc::RecvTimeoutError::Timeout) => {
                if diagnostics {
                    stats.report();
                }
                if !guard::owners(server.port())?.contains(&4) {
                    break Err("USB/IP driver disconnected".into());
                }
            }
        }
    };
    // Closing this non-persistent server releases only our attachment, even
    // after a manual detach. Never detach by a potentially reused port number.
    server.remove(BUS);
    drop(server);
    outcome
}

#[test]
fn line_input_is_only_available_to_the_driver_worker() {
    use usbip_audio::{Setup, UsbDevice, EPIPE};
    let usb =
        Arc::new(Guard::new(Uac2Device::new(config(), Audio::default()).unwrap(), 0).unwrap());
    usb.worker.set(thread::current().id()).unwrap();
    let request = Setup::parse([0x80, 6, 0, 2, 0, 0, 255, 0]);
    let bytes = usb.configuration_descriptor();
    assert!(bytes
        .windows(6)
        .any(|s| s == [17, 0x24, 0x02, 4, 0x03, 0x06]));
    assert_eq!(usb.control(request, &[]).unwrap(), bytes);
    assert!(usb.iso_endpoint(0x82).is_some());
    assert!(usb.iso_endpoint(1).is_none());
    thread::spawn(move || {
        assert_eq!(usb.control(request, &[]), Err(EPIPE));
        assert!(usb.iso_endpoint(0x82).is_none());
    })
    .join()
    .unwrap();
}
