from collections import defaultdict
from collections.abc import Callable


class EventBus:
    def __init__(self):
        self.listeners = defaultdict(list)

    def on(self, name: str, callback: Callable):
        self.listeners[name].append(callback)

        active = True

        def unsubscribe():
            nonlocal active

            if active is False:
                return

            self.listeners[name].remove(callback)
            active = False

        return unsubscribe

    def emit(self, name: str, *args, **kwargs):
        for callback in tuple(self.listeners.get(name, [])):
            callback(*args, **kwargs)
