"""Explicit registry for reviewed-anchor UNIT discover and direct entry."""

from importlib import import_module

MODULES = ("anchor_cases.core", "anchor_cases.integrity")


def load_tests(loader, tests=None, pattern=None):
    suite = loader.suiteClass()
    for name in MODULES:
        suite.addTests(loader.loadTestsFromModule(import_module(name)))
    return suite
