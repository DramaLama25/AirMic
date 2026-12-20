//! Exercise the real Studio helper entirely in memory. No server or driver.
use super::*;
use usbip_audio::{IsoTiming, Setup, UsbDevice};

fn studio(audio: Arc<Audio>) -> Guard<Uac2Device<Arc<Audio>>> {
    let usb = Guard::new(Uac2Device::new(config(), audio).unwrap(), 0).unwrap();
    usb.worker.set(thread::current().id()).unwrap();
    usb
}

#[test]
fn pcm32_stereo_line_in_at_48_khz() {
    let usb = studio(Arc::new(Audio::default()));
    let get = |bytes| usb.control(Setup::parse(bytes), &[]).unwrap();
    let descriptor = get([0x80, 6, 0, 2, 0, 0, 255, 0]);
    assert_eq!(
        descriptor.len(),
        u16::from_le_bytes([descriptor[2], descriptor[3]]) as usize
    );
    assert_eq!(get([0x80, 6, 0, 2, 0, 0, 9, 0]), descriptor[..9]);
    // Sample frequency CUR on clock 1.
    assert_eq!(get([0xa1, 1, 0, 1, 0, 1, 4, 0]), 48000u32.to_le_bytes());
    // A stereo line terminal, PCM, front-left/right, 32 valid bits.
    for expected in [
        &[17, 0x24, 2, 4, 3, 6, 0, 1, 2, 3, 0, 0, 0][..],
        &[16, 0x24, 1, 5, 0, 1, 1, 0, 0, 0, 2, 3, 0, 0, 0, 0],
        &[6, 0x24, 2, 1, 4, 32],
        &[7, 5, 0x82, 0x0d, 48, 0, 1],
    ] {
        assert_eq!(
            descriptor
                .windows(expected.len())
                .filter(|w| *w == expected)
                .count(),
            1
        );
    }
    assert_eq!(usb.iso_endpoint(0x82).unwrap().packet_ns, 125_000);
    assert!(usb.iso_endpoint(1).is_none());
    assert_eq!(config().product, "AirMic Studio");
    assert_ne!(config().serial, "AirMicLab02");
}

#[test]
fn refuse_mixed_layout_before_attachment() {
    let mono = Uac2Config {
        capture_channels: 1,
        ..config()
    };
    let raw = Uac2Device::new(mono, Audio::default()).unwrap();
    assert!(Guard::new(raw, 0).is_err());
}

#[test]
fn pcm32_packets_preserve_small_stereo_values_and_full_scale() {
    let audio = Arc::new(Audio::default());
    let usb = studio(audio.clone());
    let mut block = [0; BYTES];
    assert_eq!(block.len(), 3840);
    for (i, frame) in block.as_chunks_mut::<8>().0.iter_mut().enumerate() {
        // Adjacent PCM32 levels below the PCM16 quantization step. The
        // first frame also checks both normalized full-scale boundaries.
        let left = if i == 0 {
            1.0
        } else {
            i as f32 / 2_147_483_648.0
        };
        let right = if i == 0 {
            -1.0
        } else {
            -(i as f32) / 2_147_483_648.0
        };
        frame[..4].copy_from_slice(&left.to_le_bytes());
        frame[4..].copy_from_slice(&right.to_le_bytes());
    }
    for _ in 0..3 {
        audio.push(&block);
    }
    let mut bytes = Vec::new();
    for start_ns in [0, 5_000_000] {
        let timing = IsoTiming {
            start_ns,
            packet_ns: 125_000,
        };
        assert_eq!(usb.iso_in(0x82, timing, &[48; 40], &mut bytes), [48; 40]);
    }
    for (i, frame) in bytes.as_chunks::<8>().0.iter().enumerate() {
        let (left, right) = if i == 0 {
            (i32::MAX, i32::MIN)
        } else {
            (i as i32, -(i as i32))
        };
        assert_eq!(frame[..4], left.to_le_bytes());
        assert_eq!(frame[4..], right.to_le_bytes());
    }
    // Mute must flush both channels, including the remaining reserve.
    audio.flush();
    bytes.clear();
    let timing = IsoTiming {
        start_ns: 10_000_000,
        packet_ns: 125_000,
    };
    assert_eq!(usb.iso_in(0x82, timing, &[48; 80], &mut bytes), [48; 80]);
    assert_eq!(bytes, [0; BYTES]);
}
