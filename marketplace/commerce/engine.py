"""Orders, commission, refunds, disputes, settlement and payouts (offline).

Assumptions that still need an owner, tax and legal decision:
* The platform owes the VAT of the sale (deemed supplier of digital services),
  so commission is a share of the net price.
* The platform bears processing and dispute fees; refunds do not recover them.
* A refund after settlement may push a seller below zero. That blocks payouts;
  later sales settle it. Nothing is ever taken from another seller.
"""
from dataclasses import dataclass
from datetime import date, timedelta

from .journal import Journal
from .money import EXPONENTS, CommerceError, Split, split, whole

CLEARING, VAT, COMMISSION = "provider_clearing", "vat_payable", "commission_revenue"
PROCESSING, DISPUTE_FEES = "processing_cost", "dispute_cost"


def pending(seller):
    return f"seller_pending:{seller}"


def available(seller):
    return f"seller_available:{seller}"


def in_transit(seller):
    return f"payout_in_transit:{seller}"


@dataclass(frozen=True)
class Line:
    line_id: str
    seller: str
    category: str
    gross: int  # price paid by the buyer, VAT included
    vat_bp: int


class _Sold:
    """State of one sold line; the journal stays the financial record."""

    def __init__(self, line, commission_bp):
        self.line, self.commission_bp = line, commission_bp
        self.kept = line.gross      # part of the price that is not refunded
        self.settled = False
        self.disputed = 0           # amount withdrawn by an open or lost dispute

    def split(self, gross=None):
        return split(self.kept if gross is None else gross, self.line.vat_bp, self.commission_bp)

    @property
    def account(self):
        return (available if self.settled else pending)(self.line.seller)


class _Order:
    def __init__(self, buyer, currency, captured_on, policy_version, lines):
        self.buyer, self.currency, self.captured_on = buyer, currency, captured_on
        self.policy_version, self.lines = policy_version, lines
        self.dispute = None  # None, "open", "won" or "lost"


class Commerce:
    def __init__(self, environment, policy, hold_days):
        self.journal = Journal(environment)
        self.policy, self.hold_days = policy, whole(hold_days, "hold_days")
        self._orders, self._payouts = {}, {}

    # -- sale --------------------------------------------------------------
    def capture(self, event_id, order_id, buyer, currency, lines, processing_fee, on):
        """Record a confirmed synthetic payment for a whole order."""
        lines = tuple(lines)
        request = ("capture", order_id, buyer, currency, lines, processing_fee, on)
        with self.journal.lock:
            if (earlier := self.journal.replayed(event_id, request)) is not None:
                return earlier
            if order_id in self._orders:
                raise CommerceError(f"order {order_id} is already paid")
            if currency not in EXPONENTS or type(on) is not date or not lines:
                raise CommerceError("currency, date and at least one line are required")
            whole(processing_fee, "processing_fee")
            if len({line.line_id for line in lines}) != len(lines):
                raise CommerceError("line ids must be unique")
            sold = {}
            postings = [(PROCESSING, processing_fee), (CLEARING, -processing_fee)]
            for line in lines:
                whole(line.gross, "gross", 1)
                if not line.seller or line.seller == buyer:
                    raise CommerceError("a seller cannot buy the own product")
                sold[line.line_id] = item = _Sold(line, self.policy.rate(line.category))
                postings += self._move(item, Split(0, 0, 0, 0), item.split())
            entry = self.journal.post(event_id, request, currency, postings)
            self._orders[order_id] = _Order(buyer, currency, on, self.policy.version, sold)
            return entry

    @staticmethod
    def _move(item, before, after):
        """Postings that change a line from one split to another."""
        return [(CLEARING, after.gross - before.gross), (VAT, before.vat - after.vat),
                (COMMISSION, before.commission - after.commission), (item.account, before.seller - after.seller)]

    # -- refund and dispute --------------------------------------------------
    def refund(self, event_id, order_id, line_id, amount):
        """Partial or full. The kept part is split anew, so rounding never drifts."""
        request = ("refund", order_id, line_id, amount)
        with self.journal.lock:
            if (earlier := self.journal.replayed(event_id, request)) is not None:
                return earlier
            order, item = self._line(order_id, line_id)
            if whole(amount, "amount", 1) > item.kept:  # zero while disputed or lost
                raise CommerceError("refund exceeds the amount still kept")
            entry = self.journal.post(event_id, request, order.currency,
                                      self._move(item, item.split(), item.split(item.kept - amount)))
            item.kept -= amount
            return entry

    def open_dispute(self, event_id, order_id, fee):
        """The provider withdraws everything still kept, plus its fee."""
        request = ("open_dispute", order_id, fee)
        with self.journal.lock:
            if (earlier := self.journal.replayed(event_id, request)) is not None:
                return earlier
            order = self._order(order_id)
            if order.dispute is not None or not any(i.kept for i in order.lines.values()):
                raise CommerceError("this payment cannot be disputed")
            whole(fee, "fee")
            postings = [(DISPUTE_FEES, fee), (CLEARING, -fee)]
            for item in order.lines.values():
                postings += self._move(item, item.split(), item.split(0))
            entry = self.journal.post(event_id, request, order.currency, postings)
            for item in order.lines.values():
                item.disputed, item.kept = item.kept, 0
            order.dispute = "open"
            return entry

    def close_dispute(self, event_id, order_id, won):
        """Won: the amounts return. Lost: they stay withdrawn."""
        request = ("close_dispute", order_id, won)
        with self.journal.lock:
            if (earlier := self.journal.replayed(event_id, request)) is not None:
                return earlier
            order = self._order(order_id)
            if order.dispute != "open" or type(won) is not bool:
                raise CommerceError("there is no open dispute to close")
            postings = []
            if won:
                for item in order.lines.values():
                    postings += self._move(item, item.split(0), item.split(item.disputed))
            entry = self.journal.post(event_id, request, order.currency, postings)
            for item in order.lines.values():
                item.kept, item.disputed = (item.disputed if won else 0), 0
            order.dispute = "won" if won else "lost"
            return entry

    # -- settlement and payout -------------------------------------------------
    def settle(self, event_id, order_id, on):
        """After the holding period the sellers' shares become payable."""
        request = ("settle", order_id, on)
        with self.journal.lock:
            if (earlier := self.journal.replayed(event_id, request)) is not None:
                return earlier
            order = self._order(order_id)
            if type(on) is not date or on < order.captured_on + timedelta(days=self.hold_days):
                raise CommerceError("the holding period is not over")
            if order.dispute == "open":
                raise CommerceError("a disputed payment cannot be settled")
            items = list(order.lines.values())
            if any(item.settled for item in items):
                raise CommerceError("this order is already settled")
            postings = []
            for item in items:
                seller, amount = item.line.seller, item.split().seller
                postings += [(pending(seller), amount), (available(seller), -amount)]
            entry = self.journal.post(event_id, request, order.currency, postings)
            for item in items:
                item.settled = True
            return entry

    def request_payout(self, event_id, payout_id, seller, currency, amount):
        request = ("request_payout", payout_id, seller, currency, amount)
        with self.journal.lock:
            if (earlier := self.journal.replayed(event_id, request)) is not None:
                return earlier
            if not payout_id or payout_id in self._payouts:
                raise CommerceError("payout id is missing or already used")
            if whole(amount, "amount", 1) > -self.journal.balance(available(seller), currency):
                raise CommerceError("payout exceeds the available earnings")
            entry = self.journal.post(event_id, request, currency,
                                      [(available(seller), amount), (in_transit(seller), -amount)])
            self._payouts[payout_id] = [seller, currency, amount, "requested"]
            return entry

    def finish_payout(self, event_id, payout_id, paid):
        """Paid: the money left the provider. Failed: it is available again."""
        request = ("finish_payout", payout_id, paid)
        with self.journal.lock:
            if (earlier := self.journal.replayed(event_id, request)) is not None:
                return earlier
            payout = self._payouts.get(payout_id)
            if payout is None or payout[3] != "requested" or type(paid) is not bool:
                raise CommerceError("there is no requested payout to finish")
            seller, currency, amount, _ = payout
            entry = self.journal.post(event_id, request, currency, [
                (in_transit(seller), amount), (CLEARING if paid else available(seller), -amount)])
            payout[3] = "paid" if paid else "failed"
            return entry

    # -- reports ---------------------------------------------------------------
    def line_statement(self, order_id, line_id):
        """Everything a creator must be able to see about one sale."""
        with self.journal.lock:
            order, item = self._line(order_id, line_id)
            part = item.split()
            return {
                "currency": order.currency, "policy": order.policy_version, "buyer_paid": item.line.gross,
                "refunded_or_withdrawn": item.line.gross - item.kept, "vat": part.vat,
                "commission_bp": item.commission_bp, "commission": part.commission,
                "seller_earnings": part.seller, "settled": item.settled, "dispute": order.dispute,
                "payable_from": order.captured_on + timedelta(days=self.hold_days),
            }

    def seller_statement(self, seller, currency):
        """Without buyers and without other sellers."""
        with self.journal.lock:
            return {name: -self.journal.balance(account(seller), currency) for name, account in
                    (("pending", pending), ("available", available), ("in_transit", in_transit))}

    def dashboard(self, currency):
        """Keeps seller money, tax and platform money apart."""
        with self.journal.lock:
            totals = self.journal.balances(currency)
            items = [i for o in self._orders.values() if o.currency == currency for i in o.lines.values()]
            sellers = {a: -v for a, v in totals.items() if a.startswith(("seller_", "payout_"))}
            commission = -totals.get(COMMISSION, 0)
            costs = totals.get(PROCESSING, 0) + totals.get(DISPUTE_FEES, 0)
            clearing, vat = totals.get(CLEARING, 0), -totals.get(VAT, 0)
            owed = sum(v for v in sellers.values() if v > 0)
            return {
                "gmv": sum(i.line.gross for i in items),
                "refunded_or_withdrawn": sum(i.line.gross - i.kept for i in items),
                "commission": commission, "provider_costs": costs, "contribution": commission - costs,
                "vat_payable": vat, "seller_liabilities": owed,
                "seller_debts": -sum(v for v in sellers.values() if v < 0),
                "provider_balance": clearing, "platform_funds": clearing - owed - vat,
            }

    def reconcile(self, currency, provider_balance):
        """Difference to the balance the provider reports; zero means equal."""
        if type(provider_balance) is not int:
            raise CommerceError("provider_balance must be a whole number")
        return provider_balance - self.journal.balance(CLEARING, currency)

    # -- lookup ----------------------------------------------------------------
    def _order(self, order_id):
        if order_id not in self._orders:
            raise CommerceError(f"unknown order {order_id!r}")
        return self._orders[order_id]

    def _line(self, order_id, line_id):
        order = self._order(order_id)
        if line_id not in order.lines:
            raise CommerceError(f"unknown line {line_id!r}")
        return order, order.lines[line_id]
