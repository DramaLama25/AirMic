//! AirMic's processed PCM16 input to 24 significant bits in a 32-bit USB slot.
use std::collections::VecDeque;
use std::sync::Mutex;
use std::time::{Duration, Instant};
use usbip_audio::uac2::Uac2Streams;

const SAMPLES: usize = 480;
pub const BYTES: usize = SAMPLES * 2;
const RESERVE: usize = 3 * SAMPLES;
const LIMIT: usize = 9 * SAMPLES;
const STALE: Duration = Duration::from_millis(100);

#[derive(Default)]
pub struct Audio(Mutex<Buffer>);

#[derive(Default)]
struct Buffer {
    samples: VecDeque<i16>,
    updated: Option<Instant>,
    playing: bool,
    blocks: u64,
    samples_requested: u64,
    samples_supplied: u64,
    min_fill: usize,
    underruns: u64,
}

impl Buffer {
    fn clear_stale(&mut self, now: Instant) {
        if self.updated.is_some_and(|t| now.duration_since(t) > STALE) {
            self.samples.clear();
            self.playing = false;
            self.updated = None;
        }
    }

    fn push(&mut self, block: &[u8; BYTES], now: Instant) {
        self.blocks += 1;
        self.clear_stale(now);
        // Silence must invalidate buffered speech too. Keep the time reserve
        // full of zeros so that unmuting does not lose the start of a word.
        if block.iter().all(|v| *v == 0) {
            self.samples.clear();
            self.samples.resize(RESERVE, 0);
        } else {
            if self.samples.len() + SAMPLES > LIMIT {
                self.samples.drain(..self.samples.len() - RESERVE);
            }
            self.samples.extend(
                block
                    .as_chunks::<2>()
                    .0
                    .iter()
                    .copied()
                    .map(i16::from_le_bytes),
            );
        }
        self.updated = Some(now);
    }

    fn fill(&mut self, out: &mut [i32], now: Instant) {
        self.samples_requested += out.len() as u64;
        self.clear_stale(now);
        if !self.playing {
            self.playing = self.samples.len() >= RESERVE;
        }
        out.fill(0);
        if self.playing {
            let count = out.len().min(self.samples.len());
            self.samples_supplied += count as u64;
            self.min_fill = self.min_fill.min(self.samples.len());
            self.underruns += u64::from(count != out.len());
            for (dst, sample) in out.iter_mut().zip(self.samples.drain(..count)) {
                *dst = i32::from(sample) << 16;
            }
            self.playing = count == out.len();
        }
    }
}

impl Audio {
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
        for _ in 0..200 {
            b.push(&[0x80; BYTES], t);
        }
        assert!(b.samples.len() <= LIMIT);
        let mut out = [0; 48];
        b.fill(&mut out, t);
        assert!(out.iter().all(|v| *v == (i32::from(-32640i16) << 16)));
        b.push(&[0; BYTES], t);
        b.fill(&mut out, t);
        assert_eq!(out, [0; 48]);
        for _ in 0..4 {
            b.push(&[1; BYTES], t);
        }
        b.fill(&mut out, t + Duration::from_secs(2));
        assert_eq!(out, [0; 48]);
        assert!(b.samples.is_empty());
    }
}
