from importlib import import_module

MODULES = ["cases_0","cases_1","cases_2","cases_3","cases_4"]

def load_tests(loader, tests=None, pattern=None):
    suite = loader.suiteClass()
    for name in MODULES:
        module = import_module(f"{__name__}.{name}")
        suite.addTests(loader.loadTestsFromModule(module))
    return suite
