"""Check the configured capacity floor before the next verification phase."""
import json
import os
from pathlib import Path

from .plans import capacity


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    print(json.dumps(capacity(root, os.environ.get('KCU_VERIFY_FREE_FLOOR_GIB', '25'))))
