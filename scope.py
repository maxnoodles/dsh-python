from collections.abc import Callable


class Scope:
    def __init__(self):
        self.cleanups = []

    def add(self, cleanup: Callable):
        self.cleanups.append(cleanup)

    def dispose(self):
        for cleanup in self.cleanups:
            cleanup()
        self.cleanups.clear()
