//! Only the USB/IP client's initial request worker may schedule capture.
//! The pinned server uses one request thread per connection. Its separate
//! completion thread passes only transfers accepted by iso_endpoint().
use std::mem::{offset_of, size_of};
use std::sync::OnceLock;
use std::thread::{self, ThreadId};
use usbip_audio::{IsoEndpoint, IsoTiming, Setup, Speed, UsbDevice, EPIPE};
use windows_sys::Win32::Foundation::{ERROR_INSUFFICIENT_BUFFER, NO_ERROR};
use windows_sys::Win32::NetworkManagement::IpHelper::{GetTcpTable2, MIB_TCPROW2, MIB_TCPTABLE2};

pub struct Guard<D> {
    device: D,
    listener: u16,
    configuration: Vec<u8>,
    pub worker: OnceLock<ThreadId>,
}

impl<D: UsbDevice> Guard<D> {
    pub fn new(device: D, listener: u16) -> Result<Self, String> {
        let mut configuration = device.configuration_descriptor();
        studio_format(&mut configuration)?;
        Ok(Self {
            device,
            listener,
            configuration,
            worker: OnceLock::new(),
        })
    }
}

// usbip-audio's UAC2 implementation transfers whole 4-byte subslots but only
// advertises 24-bit PCM. Validate its capture-only layout before attachment.
// Sending float bits to an integer endpoint could produce loud digital noise.
fn studio_format(mut bytes: &mut [u8]) -> Result<(), String> {
    let mut found = [0; 4];
    while let Some(&size) = bytes.first() {
        if size < 2 || size as usize > bytes.len() {
            return Err("Malformed USB configuration descriptor".into());
        }
        let (descriptor, rest) = bytes.split_at_mut(size as usize);
        match descriptor {
            // A microphone terminal can trigger extra Windows speech processing.
            // Keep the stereo line input treatment used by the voice receiver.
            [17, 0x24, 2, 4, 1, 2, _, _, 2, 3, 0, 0, 0, ..] => {
                descriptor[4..6].copy_from_slice(&0x0603u16.to_le_bytes());
                found[0] += 1;
            }
            // AS_GENERAL, capture terminal 5, Type I, PCM, front left/right.
            [16, 0x24, 1, 5, 0, 1, 1, 0, 0, 0, 2, 3, 0, 0, 0, _] => {
                // Keep signed PCM. Windows may omit a Float32-only endpoint.
                found[1] += 1;
            }
            [6, 0x24, 2, 1, 4, 24] => {
                descriptor[5] = 32; // FORMAT_TYPE_I, 4-byte subslot, 32 valid bits
                found[2] += 1;
            }
            // Six stereo frames per high-speed USB microframe.
            [7, 5, 0x82, 0x0d, 48, 0, 1] => found[3] += 1,
            [7, 5, ..] => return Err("Unexpected USB endpoint".into()),
            _ => {}
        }
        bytes = rest;
    }
    if found != [1; 4] {
        return Err("Unexpected USB layout for 48 kHz stereo PCM32".into());
    }
    Ok(())
}

// Windows owns both ends of this local connection. The client end is the
// kernel USB/IP driver. Fail closed if there are additional clients during
// enumeration or the OS cannot confirm ownership of this connection.
pub fn owners(port: u16) -> Result<Vec<u32>, String> {
    let mut buffer = vec![0u32; 8192];
    for _ in 0..4 {
        let mut bytes = (buffer.len() * 4) as u32;
        // GetTcpTable2 fills a variable-size table aligned on a DWORD.
        // Check count against allocation before forming the row slice.
        let table = buffer.as_mut_ptr().cast::<MIB_TCPTABLE2>();
        let code = unsafe { GetTcpTable2(table, &mut bytes, 0) };
        if code == ERROR_INSUFFICIENT_BUFFER {
            buffer.resize((bytes as usize).div_ceil(4) + 256, 0);
            continue;
        }
        if code != NO_ERROR {
            return Err(format!("GetTcpTable2 failed: {code}"));
        }
        let count = buffer[0] as usize;
        let header = offset_of!(MIB_TCPTABLE2, table);
        if count > (buffer.len() * 4 - header) / size_of::<MIB_TCPROW2>() {
            return Err("Inconsistent TCP connection table".into());
        }
        let rows = unsafe {
            std::slice::from_raw_parts(
                buffer
                    .as_ptr()
                    .cast::<u8>()
                    .add(header)
                    .cast::<MIB_TCPROW2>(),
                count,
            )
        };
        let localhost = u32::from_ne_bytes([127, 0, 0, 1]);
        return Ok(rows
            .iter()
            .filter(|row| {
                row.dwState == 5
                    && row.dwRemoteAddr == localhost
                    && row.dwLocalAddr == localhost
                    && u16::from_be(row.dwRemotePort as u16) == port
            })
            .map(|row| row.dwOwningPid)
            .collect());
    }
    Err("TCP table kept changing".into())
}

impl<D: UsbDevice> UsbDevice for Guard<D> {
    fn speed(&self) -> Speed {
        self.device.speed()
    }
    fn device_descriptor(&self) -> Vec<u8> {
        self.device.device_descriptor()
    }
    fn configuration_descriptor(&self) -> Vec<u8> {
        self.configuration.clone()
    }
    fn control(&self, s: Setup, data: &[u8]) -> Result<Vec<u8>, i32> {
        let worker = thread::current().id();
        if self.worker.get().is_none() {
            if !matches!(owners(self.listener).as_deref(), Ok([4])) {
                return Err(EPIPE);
            }
            let _ = self.worker.set(worker);
        }
        if self.worker.get() != Some(&worker) {
            return Err(EPIPE);
        }
        if (s.request_type, s.request, s.value >> 8) == (0x80, 6, 2) {
            let mut cfg = self.configuration_descriptor();
            cfg.truncate(s.length as usize);
            return Ok(cfg);
        }
        self.device.control(s, data)
    }
    fn iso_endpoint(&self, address: u8) -> Option<IsoEndpoint> {
        if self.worker.get() != Some(&thread::current().id()) {
            return None;
        }
        self.device.iso_endpoint(address)
    }
    fn iso_out(&self, _: u8, _: IsoTiming, _: &[&[u8]]) {}
    fn iso_in(&self, a: u8, t: IsoTiming, c: &[usize], out: &mut Vec<u8>) -> Vec<usize> {
        self.device.iso_in(a, t, c, out)
    }
}
