//! LISQM's program for Kirin Hypha (see validation/README.md), built into its crate kirin_measure:
//!
//!     lisqm-kirin-hypha free|diffuse loudness-zwicker/N_t < SIGNAL
//!
//! SIGNAL is the sound pressure in Pa at 48 kHz, as little-endian 64-bit floats. The whole signal is pushed into the
//! engine at once; the loudness of each result is printed as JSON.

use kirin_measure::phase_d::{stream::PhaseDStream, tables::FieldType};
use std::io::Read;

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let field = match args[1].as_str() {
        "free" => FieldType::Free,
        "diffuse" => FieldType::Diffuse,
        other => panic!("{other} is not a sound field"),
    };
    assert_eq!(args[2], "loudness-zwicker/N_t", "the only quantity of this program");
    let mut bytes = Vec::new();
    std::io::stdin().read_to_end(&mut bytes).expect("a signal");
    let signal: Vec<f64> = bytes.chunks_exact(8).map(|b| f64::from_le_bytes(b.try_into().unwrap())).collect();
    let results = PhaseDStream::new(field).push(&signal);
    let loudness: Vec<String> = results.iter().map(|r| number(r.loudness)).collect();
    let rust = env!("LISQM_RUST").split(' ').nth(1).unwrap(); // "rustc 1.97.0 (...)"
    println!("{{\"runtime\": \"Rust {rust}\", \"value\": [{}]}}", loudness.join(", "));
}

/// Every digit of a value; NaN and Infinity as Python's json module reads them.
fn number(x: f64) -> String {
    if x.is_nan() {
        "NaN".into()
    } else if x.is_infinite() {
        if x > 0.0 { "Infinity".into() } else { "-Infinity".into() }
    } else {
        format!("{x:e}")
    }
}
