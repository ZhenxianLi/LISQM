"""The synthetic signals of the shared test set, made from the parameters of `make` in data/validation/samples.yaml.

Every signal is returned as sound pressure in pascals at the given sampling rate. Noises are random-phase sums of
sines whose phases come from the raw 64-bit output of NumPy's PCG64 bit generator, which NumPy keeps stable across
versions (unlike the distributions of `numpy.random.Generator`), so a seed always gives the same signal.

Levels are RMS levels in dB SPL. The level of a modulated signal is that of the whole signal, modulation included;
in a `mix`, each component has its own level. Amplitude modulation is (1 + m cos 2πf_m t), so the envelope starts
at its maximum.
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


def tone(t: np.ndarray, frequency: float, level: float) -> np.ndarray:
    """A sine of the given RMS level, starting at phase 0."""
    return np.sqrt(2) * pressure(level) * np.sin(2 * np.pi * frequency * t)


def at_level(x: np.ndarray, level: float) -> np.ndarray:
    """x scaled to the given RMS level over its whole length."""
    return x * pressure(level) / np.sqrt(np.mean(x**2))


def component(params: dict, fs: int) -> np.ndarray:
    """The signal of `make`, without the ramps at its start and end (a part of a `mix` has none of its own)."""
    kind = params["signal"]
    n = int(round(params["duration"] * fs))
    t = np.arange(n) / fs
    if kind == "silence":
        return np.zeros(n)
    if kind == "sine":
        return tone(t, params["frequency"], params["level"])
    if kind == "noise":
        return pressure(params["level"]) * noise(n, fs, params["low"], params["high"], params["shape"], params["seed"])
    if kind == "am":
        # The carrier is a tone (frequency) or a noise (shape, low, high, seed); the level is that of the result.
        if "shape" in params:
            carrier = noise(n, fs, params["low"], params["high"], params["shape"], params["seed"])
        else:
            carrier = np.sin(2 * np.pi * params["frequency"] * t)
        x = (1 + params["depth"] * np.cos(2 * np.pi * params["modulation"] * t)) * carrier
        return at_level(x, params["level"])
    if kind == "fm":
        # Sinusoidal frequency modulation: frequency ± deviation, at the modulation frequency.
        index = params["deviation"] / params["modulation"]
        phase = 2 * np.pi * params["frequency"] * t + index * np.sin(2 * np.pi * params["modulation"] * t)
        return np.sqrt(2) * pressure(params["level"]) * np.sin(phase)
    if kind == "harmonics":
        # Every multiple of the fundamental up to `high`, each at `level`, all in sine phase.
        x = np.zeros(n)
        k = 1
        while k * params["fundamental"] <= params["high"]:
            x += tone(t, k * params["fundamental"], params["level"])
            k += 1
        return x
    if kind == "mix":
        # The sum of its parts, each with its own level; they take the duration of the mix.
        x = np.zeros(n)
        for part in params["parts"]:
            x += component({**part, "duration": params["duration"]}, fs)
        return x
    if kind == "burst":
        # One tone burst of `length` seconds (its raised-cosine ramps of `ramp` seconds included), from `start`.
        on = int(round(params["length"] * fs))
        i = int(round(params["start"] * fs))
        gate = np.zeros(n)
        gate[i:i + on] = ramp(np.ones(on), fs, params["ramp"])
        return gate * tone(t, params["frequency"], params["level"])
    if kind == "bursts":
        period = params["burst"] + params["gap"]
        on = int(round(params["burst"] * fs))
        gate = np.zeros(n)
        start = 0.0
        while int(round(start * fs)) + on <= n:
            i = int(round(start * fs))
            gate[i:i + on] = ramp(np.ones(on), fs, 0.005)
            start += period
        return gate * tone(t, params["frequency"], params["level"])
    if kind == "step":
        low_level, high_level = params["levels"]
        unit = noise(n, fs, params["low"], params["high"], params["shape"], params["seed"])
        half = n // 2
        gain = np.full(n, pressure(low_level))
        gain[half:] = pressure(high_level)
        m = int(round(RAMP * fs))
        w = 0.5 - 0.5 * np.cos(np.pi * np.arange(m) / m)
        gain[half - m // 2:half - m // 2 + m] = pressure(low_level) + (pressure(high_level) - pressure(low_level)) * w
        return gain * unit
    if kind == "events":
        # A noise at `level` that rises by `rise_db` at each of `times`: linearly in dB over `rise` seconds, then
        # holds for `hold` seconds and falls back linearly in dB over `fall` seconds.
        unit = noise(n, fs, params["low"], params["high"], params["shape"], params["seed"])
        gain_db = np.zeros(n)
        for t0 in params["times"]:
            up = (t - t0) / params["rise"]
            down = 1 - (t - t0 - params["rise"] - params["hold"]) / params["fall"]
            shape = np.clip(np.minimum(up, np.minimum(1.0, down)), 0.0, 1.0)
            gain_db = np.maximum(gain_db, params["rise_db"] * shape)
        return pressure(params["level"]) * 10 ** (gain_db / 20) * unit
    if kind == "clicks":
        # Rectangular clicks of `width` samples at `peak` Pa, `rate` per second, the first at `start`.
        x = np.zeros(n)
        k = 0
        while True:
            i = int(round((params["start"] + k / params["rate"]) * fs))
            if i + params["width"] > n:
                break
            x[i:i + params["width"]] = params["peak"]
            k += 1
        return x
    raise ValueError(f"unknown signal {kind!r}")


def make(params: dict, fs: int = 48000) -> np.ndarray:
    """The signal described by a sample's `make` parameters, in Pa, with a raised-cosine ramp at each end."""
    return ramp(component(params, fs), fs)
