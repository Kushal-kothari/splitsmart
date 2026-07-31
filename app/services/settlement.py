"""Cross-expense ledger + settlement simplification.

Balances are recomputed from finalized expenses every time (source of truth is
always the expense/item data, never a cached balance). Previously
mark-as-settled transactions are netted out so re-simplifying naturally
"forgets" debts that have already been paid.
"""
import heapq
from collections import defaultdict

from app.models import Expense, Settlement
from app.services.allocation import allocate_expense


def compute_net_balances(group) -> dict:
    """member_id -> net cents. Positive = owed money (creditor), negative = owes (debtor)."""
    balances = defaultdict(int)

    for expense in group.expenses:
        if expense.status != Expense.STATUS_FINALIZED:
            continue
        result = allocate_expense(expense)
        payer_id = expense.payer_member_id
        for member_id, owed_cents in result.member_owed_cents.items():
            if member_id == payer_id:
                continue
            balances[member_id] -= owed_cents
            balances[payer_id] += owed_cents

    settled = Settlement.query.filter_by(group_id=group.id).filter(
        Settlement.settled_at.isnot(None)
    )
    for s in settled:
        balances[s.from_member_id] += s.amount_cents
        balances[s.to_member_id] -= s.amount_cents

    return dict(balances)


def simplify_debts(balances: dict) -> list:
    """Greedy largest-creditor-vs-largest-debtor netting.

    Returns a list of (from_member_id, to_member_id, amount_cents) — the
    minimal-ish set of payments needed to zero out every balance. This is a
    well-known practical approximation, not a provably minimal transaction
    count (that variant is NP-hard, related to subset-sum).
    """
    creditors = [(-amt, mid) for mid, amt in balances.items() if amt > 0]
    debtors = [(amt, mid) for mid, amt in balances.items() if amt < 0]
    heapq.heapify(creditors)
    heapq.heapify(debtors)

    transactions = []
    while creditors and debtors:
        neg_credit, creditor_id = heapq.heappop(creditors)
        credit = -neg_credit
        debt_amt, debtor_id = heapq.heappop(debtors)
        debt = -debt_amt

        settle = min(credit, debt)
        if settle > 0:
            transactions.append((debtor_id, creditor_id, settle))

        credit -= settle
        debt -= settle
        if credit > 0:
            heapq.heappush(creditors, (-credit, creditor_id))
        if debt > 0:
            heapq.heappush(debtors, (-debt, debtor_id))

    return transactions
