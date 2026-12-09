# LISQM's synthetic signals

The synthetic samples of LISQM's own runs ([data/validation/samples.yaml](../../data/validation/samples.yaml)), as
32-bit float WAV files: one channel, 48 kHz, sound pressure in pascals. Each file is named after its sample and made
from the parameters given there by [signals.py](../lisqm_validation/signals.py):

```bash
python validation/run.py sounds
```

They are kept here so that every run reads the same files, whatever the versions of NumPy and SciPy;
`validation/run.py prepare` and the tests stop if a file is no longer what its parameters make.

These signals are dedicated to the public domain under
[CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/): use them for anything, without asking.
