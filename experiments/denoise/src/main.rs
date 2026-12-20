//! AirMic Studio's local DeepFilterNet3 worker. Only the two anonymous
//! pipes carry audio. Drop all state at EOF or an explicit reset.
use df::tract::{DfParams, DfTract, RuntimeParams};
use ndarray::Array2;
use std::io::{self, Read, Write};

const CHANNELS: usize = 2;
const FRAMES: usize = 480;
const BYTES: usize = FRAMES * CHANNELS * 4;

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
    let params = RuntimeParams::default_with_ch(CHANNELS).with_atten_lim(24.);
    let clean = DfTract::new(DfParams::default(), &params)?;
    if (clean.ch, clean.sr, clean.hop_size) != (CHANNELS, 48000, FRAMES) {
        return Err("Unexpected model format".into());
    }
    let mut model = clean.clone();
    let mut block = [0; BYTES];
    let mut input = Array2::zeros((CHANNELS, FRAMES));
    let mut output = input.clone();
    let mut source = io::stdin().lock();
    let mut sink = io::stdout().lock();
    sink.write_all(b"READY DF3 48000 F32LE2 480\n")?;
    sink.flush()?;
    let mut command = [0];
    let mut reset = false;
    while source.read(&mut command)? != 0 {
        match command[0] {
            b'R' => reset = true,
            b'F' => {}
            _ => return Err("Unknown audio command".into()),
        }
        source.read_exact(&mut block)?;
        decode(&block, &mut input)?;
        // libDF v0.5.6 returns silence below this power threshold without
        // advancing its delay line. Never replay old samples after a pause.
        let power = input.iter().map(|x| x * x).sum::<f32>() / input.len() as f32;
        if power < 1e-7 {
            reset = true;
            block.fill(0);
        } else {
            if reset {
                // Reset the recurrent state, lookahead and overlap buffers.
                model = clean.clone();
                reset = false;
            }
            model.process(input.view(), output.view_mut())?;
            encode(&output, &mut block)?;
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
