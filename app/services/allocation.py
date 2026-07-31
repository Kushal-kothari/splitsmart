"""Per-expense money math: split each item among its selected consumers, then
prorate tax/tip. Everything is done in integer cents with a largest-remainder
distribution so shares always sum exactly back to the source amount (no float
drift, no pennies silently lost or gained).
"""
from collections import defaultdict


def split_amount_cents(total_cents: int, weights: list) -> list:
    """Split total_cents across len(weights) buckets proportional to weights.

    Returns a list of ints (same order/length as weights) that sums exactly to
    total_cents. Uses largest-remainder (Hamilton) apportionment.
    """
    n = len(weights)
    if n == 0:
        return []
    weight_sum = sum(weights)
    if weight_sum == 0:
        return [0] * n

    raw = [total_cents * w / weight_sum for w in weights]
    base = [int(x) for x in raw]  # floor
    remainder = total_cents - sum(base)

    remainders = sorted(range(n), key=lambda i: raw[i] - base[i], reverse=True)
    for i in range(remainder):
        base[remainders[i % n]] += 1
    return base


class AllocationResult:
    def __init__(self, member_owed_cents: dict, unassigned_item_ids: list):
        self.member_owed_cents = member_owed_cents
        self.unassigned_item_ids = unassigned_item_ids

    @property
    def is_fully_assigned(self):
        return len(self.unassigned_item_ids) == 0


def allocate_expense(expense) -> AllocationResult:
    """Compute each group member's owed amount (in cents) for one expense.

    expense: an Expense ORM instance with .items (each with .consumers) loaded.
    """
    member_item_cents = defaultdict(int)
    unassigned_item_ids = []

    for item in expense.items:
        item_total = item.unit_price_cents * item.quantity
        consumers = item.consumers
        if not consumers:
            unassigned_item_ids.append(item.id)
            continue
        weights = [c.share_weight for c in consumers]
        shares = split_amount_cents(item_total, weights)
        for consumer, share in zip(consumers, shares):
            member_item_cents[consumer.group_member_id] += share

    subtotal_of_assigned = sum(member_item_cents.values())
    member_ids = list(member_item_cents.keys())

    extras_cents = expense.tax_cents + expense.tip_cents
    if subtotal_of_assigned > 0 and extras_cents != 0:
        weights = [member_item_cents[mid] for mid in member_ids]
        extra_shares = split_amount_cents(extras_cents, weights)
    else:
        extra_shares = [0] * len(member_ids)

    member_owed_cents = {
        mid: member_item_cents[mid] + extra
        for mid, extra in zip(member_ids, extra_shares)
    }

    return AllocationResult(member_owed_cents, unassigned_item_ids)
