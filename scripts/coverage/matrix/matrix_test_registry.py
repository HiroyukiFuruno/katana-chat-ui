"""Explicit registry for matrix UNIT discover and direct entry compatibility."""

from importlib import import_module

MODULES = (
    "matrix_cases.coverage",
    "matrix_cases.scope_profile",
    "matrix_cases.artifacts",
    "matrix_cases.workspace",
    "matrix_cases.native",
)


def load_tests(loader, tests=None, pattern=None):
    suite = loader.suiteClass()
    for name in MODULES:
        suite.addTests(loader.loadTestsFromModule(import_module(name)))
    return suite
