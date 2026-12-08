"""LISQM's own runs of the listed implementations: the shared test set, the runners and the collected results.

This package prepares the inputs and collects the outputs. It never imports or calls the code of a listed project:
that happens only in the runners (validation/runners/<id>/), each in its own environment.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "validation"
RUNNERS = ROOT / "validation" / "runners"
CACHE = ROOT / ".cache" / "validation"
FS = 48000  # every prepared input is at this rate
