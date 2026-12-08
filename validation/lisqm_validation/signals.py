"""The synthetic signals of the shared test set, made from the parameters of `make` in data/validation/samples.yaml.

Every signal is returned as sound pressure in pascals at the given sampling rate. Noises are random-phase sums of
sines whose phases come from the raw 64-bit output of NumPy's PCG64 bit generator, which NumPy keeps stable across
versions (unlike the distributions of `numpy.random.Generator`), so a seed always gives the same signal.
"""

from __future__ import annotations

import numpy as np

P_REF = 20e-6  # reference sound pressure, Pa
RAMP = 0.010  # raised-cosine ramp at the start and the end of every signal, s


def pressure(level_db: float) -> float:
    """RMS sound pressure in Pa of a level in dB SPL."""
    return P_REF * 10 ** (level_db / 20)


def uniform(seed: int, n: int) -> np.ndarray:
    """n numbers in [0, 1) from the raw output of PCG64, stable across NumPy versions."""
    raw = np.random.PCG64(seed).random_raw(n)
    return (raw >> np.uint64(11)).astype(np.float64) / 2.0**53


def ramp(x: np.ndarray, fs: int, seconds: float = RAMP) -> np.ndarray:
    """Raised-cosine fade-in and fade-out."""
    n = int(round(seconds * fs))
    if n == 0 or 2 * n > len(x):
        return x
    w = 0.5 - 0.5 * np.cos(np.pi * np.arange(n) / n)
    y = x.copy()
    y[:n] *= w
    y[-n:] *= w[::-1]
    return y


def noise(n: int, fs: int, low: float, high: float, shape: str, seed: int) -> np.ndarray:
    """Band-limited noise with unit RMS: equal-amplitude (white) or 1/sqrt(f) (pink) components between low and
    high, with random phases."""
    if shape not in ("white", "pink"):
        raise ValueError(f"unknown noise shape {shape!r}")
    k = np.arange(n // 2 + 1)
    f = k * fs / n
    band = (f >= low) & (f <= high) & (k > 0)
    if not band.any():
        raise ValueError(f"no frequency component between {low} and {high} Hz")
    amplitude = np.zeros_like(f)
    amplitude[band] = 1.0 if shape == "white" else 1.0 / np.sqrt(f[band])
    phase = 2 * np.pi * uniform(seed, len(f))
    x = np.fft.irfft(amplitude * np.exp(1j * phase), n)
    return x / np.sqrt(np.mean(x**2))


def make(params: dict, fs: int = 48000) -> np.ndarray:
    """The signal described by a sample's `make` parameters, in Pa."""
    kind = params["signal"]
    n = int(round(params["duration"] * fs))
    t = np.arange(n) / fs
    if kind == "sine":
        x = np.sqrt(2) * pressure(params["level"]) * np.sin(2 * np.pi * params["frequency"] * t)
    elif kind == "noise":
        x = pressure(params["level"]) * noise(n, fs, params["low"], params["high"], params["shape"], params["seed"])
    elif kind == "am":
        carrier = np.sin(2 * np.pi * params["frequency"] * t)
        x = (1 + params["depth"] * np.cos(2 * np.pi * params["modulation"] * t)) * carrier
        x *= pressure(params["level"]) / np.sqrt(np.mean(x**2))
    elif kind == "bursts":
        period = params["burst"] + params["gap"]
        on = int(round(params["burst"] * fs))
        gate = np.zeros(n)
        start = 0.0
        while int(round(start * fs)) + on <= n:
            i = int(round(start * fs))
            gate[i:i + on] = ramp(np.ones(on), fs, 0.005)
            start += period
        x = gate * np.sqrt(2) * pressure(params["level"]) * np.sin(2 * np.pi * params["frequency"] * t)
    elif kind == "step":
        low_level, high_level = params["levels"]
        unit = noise(n, fs, params["low"], params["high"], params["shape"], params["seed"])
        half = n // 2
        gain = np.full(n, pressure(low_level))
        gain[half:] = pressure(high_level)
        m = int(round(RAMP * fs))
        w = 0.5 - 0.5 * np.cos(np.pi * np.arange(m) / m)
        gain[half - m // 2:half - m // 2 + m] = pressure(low_level) + (pressure(high_level) - pressure(low_level)) * w
        x = gain * unit
    else:
        raise ValueError(f"unknown signal {kind!r}")
    return ramp(x, fs)
