//! Studio's 10 ms input blocks contain interleaved Float32 LE stereo.
use std::collections::VecDeque;
use std::sync::Mutex;
use std::time::{Duration, Instant};
use usbip_audio::uac2::Uac2Streams;

pub const RATE: u32 = 48_000;
pub const CHANNELS: u16 = 2;
const SAMPLES: usize = (RATE / 100) as usize * CHANNELS as usize;
pub const BYTES: usize = SAMPLES * size_of::<f32>();
const RESERVE: usize = 3 * SAMPLES;
const LIMIT: usize = 9 * SAMPLES;
const STALE: Duration = Duration::from_millis(100);

#[derive(Default)]
pub struct Audio(Mutex<Buffer>);

#[derive(Default)]
struct Buffer {
    samples: VecDeque<f32>,
    updated: Option<Instant>,
    playing: bool,
    low_latency: bool,
    extra_blocks: usize,
    blocks: u64,
    samples_requested: u64,
    samples_supplied: u64,
    min_fill: usize,
    underruns: u64,
}

impl Buffer {
    // A stable wired link can start on the first 10 ms block. Each
    // underrun buys another block of jitter protection up to the normal
    // reserve. A new session or an explicit mute restores the fast start.
    fn reserve(&self) -> usize {
        if self.low_latency {
            (1 + self.extra_blocks) * SAMPLES
        } else {
            RESERVE
        }
    }

    fn clear_stale(&mut self, now: Instant) {
        if self.updated.is_some_and(|t| now.duration_since(t) > STALE) {
            self.samples.clear();
            self.playing = false;
            self.extra_blocks = 0;
            self.updated = None;
        }
    }

    fn flush(&mut self, now: Instant) {
        self.samples.clear();
        self.extra_blocks = 0;
        // Polls between reset and the first speech block are intentional
        // silence, so they must not inflate the adaptive reserve.
        if self.low_latency {
            self.playing = false;
        } else {
            self.samples.resize(RESERVE, 0.0);
        }
        self.updated = Some(now);
    }

    fn push(&mut self, block: &[u8; BYTES], now: Instant) {
        self.blocks += 1;
        self.clear_stale(now);
        let samples = block
            .as_chunks::<4>()
            .0
            .iter()
            .copied()
            .map(f32::from_le_bytes);
        // Ordinary silence from a speech filter belongs in the queue.
        // Only an explicit reset or an invalid block discards earlier speech.
        if samples.clone().any(|v| !v.is_finite() || v.abs() > 1.0) {
            self.flush(now);
        } else {
            let limit = if self.low_latency { 4 * SAMPLES } else { LIMIT };
            if self.samples.len() + SAMPLES > limit {
                self.samples.drain(..self.samples.len() - self.reserve());
            }
            self.samples.extend(samples);
        }
        self.updated = Some(now);
    }

    fn fill(&mut self, out: &mut [i32], now: Instant) {
        self.samples_requested += out.len() as u64;
        self.clear_stale(now);
        if !self.playing {
            self.playing = self.samples.len() >= self.reserve();
        }
        out.fill(0);
        if self.playing {
            let count = out.len().min(self.samples.len());
            self.samples_supplied += count as u64;
            self.min_fill = self.min_fill.min(self.samples.len());
            self.underruns += u64::from(count != out.len());
            for (dst, sample) in out.iter_mut().zip(self.samples.drain(..count)) {
                // Map normalized stereo to signed PCM32 for Windows UAC2.
                // A saturating cast maps +1.0 to i32::MAX and -1.0 to MIN.
                *dst = (sample * 2_147_483_648.0).round() as i32;
            }
            self.playing = count == out.len();
            if !self.playing && self.reserve() < RESERVE {
                self.extra_blocks += 1;
            }
        }
    }
}

impl Audio {
    pub fn new(low_latency: bool) -> Self {
        Self(Mutex::new(Buffer {
            low_latency,
            ..Buffer::default()
        }))
    }

    pub fn report(&self) {
        let mut b = self.0.lock().unwrap();
        eprintln!(
            "input blocks {}, USB requested {}, supplied {}, reserve {}, min {}, underruns {}",
            b.blocks,
            b.samples_requested,
            b.samples_supplied,
            b.samples.len(),
            b.min_fill,
            b.underruns
        );
        b.min_fill = LIMIT;
    }
    pub fn flush(&self) {
        self.0.lock().unwrap().flush(Instant::now());
    }

    pub fn push(&self, block: &[u8; BYTES]) {
        self.0.lock().unwrap().push(block, Instant::now());
    }
}

impl Uac2Streams for Audio {
    fn playback(&self, _: u64, _: &[i32]) {}
    fn capture(&self, _: u64, out: &mut [i32]) {
        self.0.lock().unwrap().fill(out, Instant::now());
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn bounded_latency_silence_and_stalls() {
        let t = Instant::now();
        let mut b = Buffer::default();
        let mut block = [0; BYTES];
        for sample in block.as_chunks_mut::<4>().0 {
            sample.copy_from_slice(&(-0.25f32).to_le_bytes());
        }
        for _ in 0..200 {
            b.push(&block, t);
        }
        assert!(b.samples.len() <= LIMIT);
        let mut out = [0; 48];
        b.fill(&mut out, t);
        assert_eq!(out, [-536_870_912; 48]);
        b.flush(t);
        b.fill(&mut out, t);
        assert_eq!(out, [0; 48]);
        for _ in 0..4 {
            b.push(&block, t);
        }
        b.fill(&mut out, t + Duration::from_secs(2));
        assert_eq!(out, [0; 48]);
        assert!(b.samples.is_empty());
    }

    #[test]
    fn silence_after_two_frames_preserves_both() {
        let t = Instant::now();
        let mut b = Buffer::default();
        let mut block = [0; BYTES];
        block[..4].copy_from_slice(&0.5f32.to_le_bytes());
        b.push(&block, t);
        b.push(&block, t);
        b.push(&[0; BYTES], t);
        let mut out = [0; RESERVE];
        b.fill(&mut out, t);
        assert_eq!(
            (out[0], out[SAMPLES], out[2 * SAMPLES]),
            (1 << 30, 1 << 30, 0)
        );
    }

    #[test]
    fn fast_start_recovers_after_jitter_and_resets_on_mute() {
        let t = Instant::now();
        let mut b = Buffer {
            low_latency: true,
            ..Buffer::default()
        };
        let mut block = [0; BYTES];
        block[..4].copy_from_slice(&0.5f32.to_le_bytes());
        let mut out = [0; SAMPLES];
        for depth in 1..=3 {
            assert_eq!(b.reserve(), depth * SAMPLES);
            for _ in 1..depth {
                b.push(&block, t);
                b.fill(&mut out, t);
                assert_eq!(out, [0; SAMPLES]);
            }
            b.push(&block, t);
            for _ in 0..depth {
                b.fill(&mut out, t);
                assert_eq!(out[0], 1 << 30);
            }
            b.fill(&mut out, t);
            assert_eq!(out, [0; SAMPLES]);
        }
        assert_eq!(b.reserve(), RESERVE);
        for _ in 0..100 {
            b.push(&block, t);
            assert!(b.samples.len() <= 4 * SAMPLES);
        }
        b.flush(t);
        assert_eq!(b.reserve(), SAMPLES);
        for ms in [0, 11] {
            b.fill(&mut out, t + Duration::from_millis(ms));
            assert_eq!(out, [0; SAMPLES]);
        }
        let resume = t + Duration::from_millis(20);
        b.push(&block, resume);
        b.fill(&mut out, resume);
        assert_eq!(out[0], 1 << 30);
        assert_eq!(b.reserve(), SAMPLES);
    }

    #[test]
    fn invalid_float_block_flushes_both_channels() {
        let t = Instant::now();
        for invalid in [f32::NAN, f32::INFINITY, f32::NEG_INFINITY, -1.01, 1.01] {
            let mut b = Buffer::default();
            let mut block = [0; BYTES];
            block[..4].copy_from_slice(&0.5f32.to_le_bytes());
            for _ in 0..3 {
                b.push(&block, t);
            }
            block[BYTES - 4..].copy_from_slice(&invalid.to_le_bytes());
            b.push(&block, t);
            let mut out = [1; SAMPLES];
            b.fill(&mut out, t);
            assert_eq!(out, [0; SAMPLES]);
        }
    }
}
