"""Preserve partial instrumented output after a failed native stage."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from scripts.verification.records import preserve


if __name__ == '__main__':
    output = Path('/artifacts/recovered-target')
    output.mkdir(exist_ok=False)
    preserve(Path('/cov-target'), output)
