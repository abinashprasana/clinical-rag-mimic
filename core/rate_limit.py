"""How often one address may ask, counted in this process."""
from collections import OrderedDict, deque
import math
import threading
import time


class RateLimiter:
    MAX_KEYS = 10_000

    def __init__(self, limit, window_seconds, clock=time.monotonic):
        self.limit, self.window, self.clock = limit, window_seconds, clock
        self._asked = OrderedDict()
        self._lock = threading.Lock()

    def wait_seconds(self, key):
        """0 when the request may go ahead (and counts it), otherwise how long
        until the next one may."""
        now = self.clock()
        with self._lock:
            times = self._asked.setdefault(key, deque())
            self._asked.move_to_end(key)
            while len(self._asked) > self.MAX_KEYS:
                self._asked.popitem(last=False)
            while times and now - times[0] >= self.window:
                times.popleft()
            if len(times) >= self.limit:
                return math.ceil(self.window - (now - times[0]))
            times.append(now)
            return 0
