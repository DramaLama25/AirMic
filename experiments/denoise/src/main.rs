//! AirMic Studio's local DeepFilterNet3 worker. Only the two anonymous
//! pipes carry audio. Drop all state at EOF or an explicit reset.
use df::tract::{DfParams, DfTract, ReduceMask, RuntimeParams};
use ndarray::Array2;
use std::io::{self, Read, Write};

const CHANNELS: usize = 2;
const FRAMES: usize = 480;
const BYTES: usize = FRAMES * CHANNELS * 4;
const DELAY: usize = 3; // Two hops of lookahead and one of STFT overlap.

// Pinned libDF 0.5.6 skips quiet inputs without advancing its delay line.
// Its power check scans the whole array, but analysis and synthesis zip
// rows with the two model channels. Supply a third, power-only row while
// draining. No padding signal ever enters either audio channel. Recheck
// this assumption and the equivalence test before updating the dependency.
fn drain_input() -> Array2<f32> {
    let mut pad = Array2::zeros((CHANNELS + 1, FRAMES));
    pad[[CHANNELS, 0]] = 1. / 64.; // Mean square > 1e-7 across all rows.
    pad
}

fn params() -> RuntimeParams {
    // Keep libDF's default shared gain mask explicit. The power-only row
    // must not change how gains are applied. Learned masks have one row
    // for both channels. The silence mask has two identical all-zero rows.
    RuntimeParams::default_with_ch(CHANNELS)
        .with_mask_reduce(ReduceMask::MEAN)
        .with_atten_lim(24.)
}

fn decode(block: &[u8; BYTES], samples: &mut Array2<f32>) -> io::Result<()> {
    for (i, bytes) in block.as_chunks::<4>().0.iter().enumerate() {
        let v = f32::from_le_bytes(*bytes);
        if !v.is_finite() {
            return Err(io::Error::other("Non-finite input"));
        }
        samples[[i % CHANNELS, i / CHANNELS]] = v;
    }
    Ok(())
}

fn encode(samples: &Array2<f32>, block: &mut [u8; BYTES]) -> io::Result<()> {
    for (i, bytes) in block.as_chunks_mut::<4>().0.iter_mut().enumerate() {
        let v = samples[[i % CHANNELS, i / CHANNELS]];
        if !v.is_finite() {
            return Err(io::Error::other("Non-finite output"));
        }
        *bytes = v.to_le_bytes();
    }
    Ok(())
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let clean = DfTract::new(DfParams::default(), &params())?;
    if (clean.ch, clean.sr, clean.hop_size) != (CHANNELS, 48000, FRAMES)
        || clean.df_states.len() != CHANNELS
        || clean.fft_size != 2 * FRAMES
        || clean.lookahead + 1 != DELAY
    {
        return Err("Unexpected model format".into());
    }
    let mut model = clean.clone();
    let mut block = [0; BYTES];
    let mut input = Array2::zeros((CHANNELS, FRAMES));
    let mut output = input.clone();
    let padding = drain_input();
    let mut drained = Array2::zeros(padding.dim());
    let mut source = io::stdin().lock();
    let mut sink = io::stdout().lock();
    sink.write_all(b"READY DF3 48000 F32LE2 480\n")?;
    sink.flush()?;
    let mut command = [0];
    let mut remaining = 0;
    while source.read(&mut command)? != 0 {
        match command[0] {
            b'R' => remaining = 0, // A mute/reset drops even a partial tail.
            b'F' => {}
            _ => return Err("Unknown audio command".into()),
        }
        source.read_exact(&mut block)?;
        decode(&block, &mut input)?;
        let power = input.iter().map(|x| x * x).sum::<f32>() / input.len() as f32;
        if power < 1e-7 {
            if remaining == 0 {
                block.fill(0);
            } else {
                model.process(padding.view(), drained.view_mut())?;
                if drained.row(CHANNELS).iter().any(|&v| v != 0.) {
                    return Err("Unexpected model output channel".into());
                }
                encode(&drained, &mut block)?;
                remaining -= 1;
            }
        } else {
            if remaining == 0 {
                // Never carry old history across a pause or an explicit reset.
                model = clean.clone();
            }
            model.process(input.view(), output.view_mut())?;
            encode(&output, &mut block)?;
            remaining = DELAY;
        }
        sink.write_all(&block)?;
        sink.flush()?;
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn power_row_never_enters_the_model() {
        let mut normal = DfTract::new(DfParams::default(), &params()).unwrap();
        let mut padded = normal.clone();
        let mut input = Array2::zeros((CHANNELS, FRAMES));
        let mut expected = input.clone();
        let mut pad = drain_input();
        let mut actual = Array2::zeros(pad.dim());
        for n in 0..16 {
            // Exercise zero gains, no gains, learned gains, and learned
            // gains plus deep filtering, irrespective of predicted SNR.
            let high = f32::INFINITY;
            let low = f32::NEG_INFINITY;
            for model in [&mut normal, &mut padded] {
                model.min_db_thresh = if n % 4 == 0 { high } else { low };
                model.max_db_erb_thresh = if n % 4 == 1 { low } else { high };
                model.max_db_df_thresh = if n % 4 == 2 { low } else { high };
            }
            for i in 0..FRAMES {
                input[[n % 2, i]] = 0.1 * ((n * FRAMES + i) as f32 * 0.127).sin();
            }
            for ch in 0..CHANNELS {
                pad.row_mut(ch).assign(&input.row(ch));
            }
            normal.process(input.view(), expected.view_mut()).unwrap();
            padded.process(pad.view(), actual.view_mut()).unwrap();
            for ((ch, i), sample) in expected.indexed_iter() {
                assert_eq!(actual[[ch, i]].to_bits(), sample.to_bits());
            }
            assert!(actual.row(CHANNELS).iter().all(|&x| x == 0.));
        }
    }

    #[test]
    fn channels_are_planar_inside_the_model_only() {
        let mut block = [0; BYTES];
        let mut data = Array2::zeros((CHANNELS, FRAMES));
        for n in 0..FRAMES {
            data[[0, n]] = n as f32 * f32::EPSILON;
            data[[1, n]] = -1. + n as f32 * f32::EPSILON;
        }
        encode(&data, &mut block).unwrap();
        assert_eq!(&block[4..8], &(-1f32).to_le_bytes());
        assert_eq!(&block[8..12], &f32::EPSILON.to_le_bytes());
        let mut out = Array2::zeros((CHANNELS, FRAMES));
        decode(&block, &mut out).unwrap();
        assert_eq!(out, data);
        block[0..4].copy_from_slice(&f32::NAN.to_le_bytes());
        assert!(decode(&block, &mut out).is_err());
    }
}
