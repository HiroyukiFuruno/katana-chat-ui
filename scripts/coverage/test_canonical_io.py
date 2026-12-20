"""Compatibility discover entry for split UNIT cases."""

import importlib as _importlib
globals()["load_tests"] = _importlib.import_module("canonical_io_cases").load_tests
