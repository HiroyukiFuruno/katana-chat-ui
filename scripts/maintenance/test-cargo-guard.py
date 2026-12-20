#!/usr/bin/env python3
"""Aggregate regression tests for the KCU Cargo/cache serialization guard."""

from __future__ import annotations

import unittest

from test_cargo_guard_integration_case import CargoGuardIntegrationTests
from test_cargo_guard_leases import CargoGuardLeaseTests
from test_cargo_guard_metadata import CargoGuardMetadataTests
from test_cargo_guard_targets import CargoGuardTargetTests


if __name__ == "__main__":
    unittest.main()
