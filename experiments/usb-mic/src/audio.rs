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
// Keep at most the existing 100 ms freshness window. A 10 ms block can
// arrive just before, rather than just after, a Windows capture request.
const LIMIT: usize = 10 * SAMPLES;
const STALE: Duration = Duration::from_millis(100);

#[derive(Default)]
pub struct Audio(Mutex<Buffer>);

#[derive(Default)]
struct Buffer {
    samples: VecDeque<f32>,
    updated: Option<Instant>,
    last_read: Option<Instant>,
    recent_gap: Duration,
    playing: bool,
    low_latency: bool,
    extra_blocks: usize,
    blocks: u64,
    samples_requested: u64,
    samples_supplied: u64,
    min_fill: usize,
    underruns: u64,
    trimmed: u64,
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
            self.recent_gap = Duration::ZERO;
            self.updated = None;
        }
    }

    fn flush(&mut self, now: Instant) {
        self.samples.clear();
        self.extra_blocks = 0;
        self.recent_gap = Duration::ZERO;
        // Polls between reset and the first speech block are intentional
        // silence, so they must not inflate the adaptive reserve.
        if self.low_latency {
            self.playing = false;
        } else {
            self.samples.resize(RESERVE, 0.0);
        }
        self.updated = Some(now);
    }

    fn keep_newest(&mut self, limit: usize) {
        // Both the producer and UAC2 consume complete stereo frames. Trim
        // only the excess, even when the last USB read split a 10 ms block.
        // Discarding the entire cushion here makes the next burst run dry.
        let excess = self.samples.len().saturating_sub(limit);
        if excess != 0 {
            debug_assert_eq!(excess % CHANNELS as usize, 0);
            self.samples.drain(..excess);
            self.trimmed += excess as u64;
        }
    }

    fn warm_start(&self) -> usize {
        // If a Windows client opens mid-stream, use the audio already on
        // hand to cover a recent delivery gap. Never wait for this much
        // data, or force a stable wired link to start 100 ms behind.
        if self.low_latency {
            return self.reserve();
        }
        let gap = self.recent_gap.as_micros().div_ceil(10_000) as usize * SAMPLES;
        if gap <= RESERVE {
            RESERVE
        } else {
            // A call can start at any point in the sender's 10 ms cycle.
            (gap + SAMPLES).min(LIMIT)
        }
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
            if let Some(last) = self.updated {
                // Forget an isolated spike at 10 ms per second of audio.
                self.recent_gap = self
                    .recent_gap
                    .saturating_sub(Duration::from_micros(100))
                    .max(now.duration_since(last));
            }
            let limit = if self.low_latency { 4 * SAMPLES } else { LIMIT };
            self.keep_newest(limit - SAMPLES);
            self.samples.extend(samples);
        }
        self.updated = Some(now);
    }

    fn fill(&mut self, out: &mut [i32], now: Instant) {
        self.samples_requested += out.len() as u64;
        self.clear_stale(now);
        if self.last_read.is_none_or(|t| now.duration_since(t) > STALE) {
            self.playing = false;
            self.keep_newest(self.warm_start());
        }
        self.last_read = Some(now);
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
            "input blocks {}, USB requested {}, supplied {}, reserve {}, min {}, underruns {}, trimmed samples {}",
            b.blocks,
            b.samples_requested,
            b.samples_supplied,
            b.samples.len(),
            b.min_fill,
            b.underruns,
            b.trimmed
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

    fn stereo(id: i32) -> [u8; BYTES] {
        let mut block = [0; BYTES];
        let sample = id as f32 / 2_147_483_648.0;
        for pair in block.as_chunks_mut::<8>().0 {
            pair[..4].copy_from_slice(&sample.to_le_bytes());
            pair[4..].copy_from_slice(&(-sample).to_le_bytes());
        }
        block
    }

    #[test]
    fn burst_overflow_drops_only_the_oldest_half_block() {
        let t = Instant::now();
        let mut b = Buffer::default();
        for id in 1..=3 {
            b.push(&stereo(id), t);
        }
        let mut half = [0; SAMPLES / 2];
        b.fill(&mut half, t);
        assert_eq!(&half[..2], &[1, -1]);
        for id in 4..=11 {
            b.push(&stereo(id), t);
        }
        assert_eq!(b.trimmed, (SAMPLES / 2) as u64);
        let mut out = [0; SAMPLES];
        for id in 2..=11 {
            b.fill(&mut out, t + Duration::from_millis((id - 2) as u64 * 10));
            assert!(out.as_chunks::<2>().0.iter().all(|&pair| pair == [id, -id]));
        }
        assert_eq!(b.underruns, 0);
    }

    #[test]
    fn repeated_catch_up_bursts_leave_no_silent_holes() {
        let t = Instant::now();
        let mut b = Buffer::default();
        let mut out = [0; SAMPLES];
        // Windows opens before the sender starts. Each 80 ms delivery
        // burst lands while 20 ms from the preceding batch is still queued.
        b.fill(&mut out, t);
        for id in 1..=2 {
            b.push(&stereo(id), t);
        }
        for burst in 0..25 {
            let now = t + Duration::from_millis(burst * 80);
            for i in 0..8 {
                b.push(&stereo((burst * 8 + i + 3) as i32), now);
            }
            for i in 0..8 {
                b.fill(&mut out, now + Duration::from_millis(i * 10));
                let id = (burst * 8 + i + 1) as i32;
                assert!(out.as_chunks::<2>().0.iter().all(|&pair| pair == [id, -id]));
            }
        }
        assert_eq!((b.trimmed, b.underruns), (0, 0));
    }

    #[test]
    fn opening_after_idle_uses_only_recent_history_and_respects_resets() {
        let t = Instant::now();
        let mut b = Buffer::default();
        let mut out = [0; SAMPLES];
        for i in 1..=20 {
            b.push(&stereo(i), t + Duration::from_millis(i as u64 * 10));
        }
        b.fill(&mut out, t + Duration::from_millis(200));
        assert_eq!(out[0], 18);
        let resume = t + Duration::from_millis(340);
        for i in 21..=28 {
            b.push(&stereo(i), resume - Duration::from_millis(80));
        }
        for i in 29..=36 {
            b.push(&stereo(i), resume);
        }
        b.fill(&mut out, resume);
        assert_eq!(out[0], 28);
        b.flush(resume);
        assert_eq!(b.warm_start(), RESERVE);
        b.fill(&mut out, resume);
        assert_eq!(out, [0; SAMPLES]);
        for i in 37..=44 {
            b.push(&stereo(i), resume + Duration::from_millis(80));
        }
        b.fill(&mut out, resume + Duration::from_millis(181));
        assert_eq!(out, [0; SAMPLES]);
        assert_eq!(b.warm_start(), RESERVE);
    }

    #[test]
    fn warm_start_never_waits_for_the_peak_and_returns_to_normal() {
        let mut b = Buffer::default();
        let t = Instant::now();
        b.push(&stereo(1), t);
        let burst = t + Duration::from_millis(95);
        for id in 2..=3 {
            b.push(&stereo(id), burst);
        }
        assert_eq!(b.warm_start(), LIMIT);
        let mut out = [0; SAMPLES];
        b.fill(&mut out, burst);
        assert_eq!(out[0], 1);
        for i in 1..=700 {
            b.push(&stereo(4), burst + Duration::from_millis(i * 10));
        }
        assert_eq!(b.warm_start(), RESERVE);
        b.low_latency = true;
        b.recent_gap = STALE;
        assert_eq!(b.warm_start(), SAMPLES);
    }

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
