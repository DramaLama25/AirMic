//! In-memory format check only. Never starts a server or attaches a device.
use usbip_audio::uac2::{Uac2Config, Uac2Device, Uac2Streams};
use usbip_audio::{IsoTiming, UsbDevice};

struct Block([i16; 480]);

impl Uac2Streams for Block {
    fn playback(&self, _: u64, _: &[i32]) {
        panic!("this device must never request playback");
    }

    fn capture(&self, frame: u64, samples: &mut [i32]) {
        for (i, dst) in samples.iter_mut().enumerate() {
            // The USB class descriptor specifies 24 significant bits at the
            // top of a 32-bit slot. Sign-extend before aligning our PCM16.
            *dst = i32::from(self.0[frame as usize + i]) << 16;
        }
    }
}

#[test]
fn one_airmic_block_with_no_playback_interface() {
    // All IDs below are inert test data. Never present them to a real host.
    let config = Uac2Config {
        vendor_id: 0,
        product_id: 0,
        bcd_device: 0x0100,
        manufacturer: "Test".into(),
        product: "In-memory format check".into(),
        serial: "0".into(),
        sample_rate: 48000,
        playback_channels: 0,
        capture_channels: 1,
        playback_name: None,
        capture_name: Some("AirMic".into()),
        capture_connector: false,
    };
    let mut pcm = std::array::from_fn(|i| (i as i16).wrapping_mul(997));
    pcm[..5].copy_from_slice(&[i16::MIN, -1, 0, 1, i16::MAX]);
    let device = Uac2Device::new(config, Block(pcm)).unwrap();
    // Two separate requests exercise continuity across the 5 ms boundary.
    let mut data = Vec::new();
    for start_ns in [0, 5_000_000] {
        let timing = IsoTiming {
            start_ns,
            packet_ns: 125_000,
        };
        let lengths = device.iso_in(0x82, timing, &[24; 40], &mut data);
        assert_eq!(lengths, [24; 40]);
    }
    assert_eq!(data.len(), 480 * 4);
    for (sample, slot) in pcm.iter().zip(data.as_chunks::<4>().0) {
        let [lo, hi] = sample.to_le_bytes();
        assert_eq!(*slot, [0, 0, lo, hi]);
    }
}
