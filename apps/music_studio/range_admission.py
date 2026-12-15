"""Default-off LAB-only FIFO for concurrent verified playback Range reads.

The underlying read locks already serialize one owner's reconstruction.
Queue before acquiring any snapshot lease or read slot; do not hold this
gate while streaming. Database/host/process budgets remain authoritative.
This is process-local, not a distributed fairness or live admission policy.
"""
from collections import deque
from contextlib import contextmanager
from threading import Condition

from .jobs import Busy


class RangeAdmissionQueue:
    def __init__(self, *, total=8, per_owner=4, wait=22.0):
        self._condition = Condition()
        self._pending = {}
        self._total = 0
        self._limit = total
        self._per_owner = per_owner
        self._wait = wait

    @contextmanager
    def enter(self, owner):
        token = object()
        with self._condition:
            queue = self._pending.get(owner)
            if self._total >= self._limit or (queue is not None and len(queue) >= self._per_owner):
                raise Busy("LAB range queue full")
            if queue is None:
                queue = self._pending[owner] = deque()
            queue.append(token)
            self._total += 1
            self._condition.notify_all()
        try:
            with self._condition:
                if not self._condition.wait_for(lambda: queue[0] is token, timeout=self._wait):
                    raise Busy("LAB range queue deadline")
            yield
        finally:
            with self._condition:
                queue.remove(token)
                self._total -= 1
                if not queue:
                    del self._pending[owner]
                self._condition.notify_all()


range_queue = RangeAdmissionQueue()
