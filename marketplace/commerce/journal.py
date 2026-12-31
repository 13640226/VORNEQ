"""Append-only double-entry journal held in memory."""
from collections import defaultdict
from dataclasses import dataclass
from threading import RLock

from .money import EXPONENTS, CommerceError

SYNTHETIC_ENVIRONMENTS = frozenset({"test", "development"})


@dataclass(frozen=True)
class Entry:
    number: int
    event_id: str
    request: tuple   # what was asked for; a repeated event must match it
    currency: str
    postings: tuple  # ((account, amount), ...); debit positive, credit negative


class Journal:
    def __init__(self, environment):
        if environment not in SYNTHETIC_ENVIRONMENTS:
            raise CommerceError(f"the offline journal refuses environment {environment!r}")
        self.environment = environment
        self.lock = RLock()
        self._entries, self._by_event = [], {}

    @property
    def entries(self):
        return tuple(self._entries)

    def replayed(self, event_id, request):
        """Earlier entry of the same event, or None. Other content is refused."""
        if not isinstance(event_id, str) or not event_id.strip():
            raise CommerceError("event_id is required")
        entry = self._by_event.get(event_id)
        if entry is not None and entry.request != request:
            raise CommerceError(f"event {event_id} was already used for another request")
        return entry

    def post(self, event_id, request, currency, postings):
        with self.lock:
            earlier = self.replayed(event_id, request)
            if earlier is not None:
                return earlier
            if currency not in EXPONENTS:
                raise CommerceError(f"unknown currency {currency!r}")
            totals = defaultdict(int)
            for account, amount in postings:
                if type(amount) is not int:
                    raise CommerceError("postings use whole minor units")
                totals[account] += amount
            if sum(totals.values()) != 0:
                raise CommerceError("entry does not balance")
            entry = Entry(len(self._entries) + 1, event_id, request, currency,
                          tuple((a, v) for a, v in totals.items() if v))
            self._entries.append(entry)
            self._by_event[event_id] = entry
            return entry

    def balance(self, account, currency):
        with self.lock:
            return sum(v for e in self._entries if e.currency == currency for a, v in e.postings if a == account)

    def balances(self, currency):
        with self.lock:
            totals = defaultdict(int)
            for entry in self._entries:
                if entry.currency == currency:
                    for account, amount in entry.postings:
                        totals[account] += amount
            return dict(totals)
