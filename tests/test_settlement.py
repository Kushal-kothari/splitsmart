from app.extensions import db
from app.models import Expense, ExpenseItem, Group, GroupMember, ItemConsumer, Settlement, User
from app.services.settlement import compute_net_balances, simplify_debts


def test_simplify_debts_exact_zero_sum():
    balances = {"a": 500, "b": -300, "c": -200}
    txns = simplify_debts(balances)

    assert sum(amt for _, _, amt in txns) == 500
    # nets back out to the original balances
    net = {}
    for frm, to, amt in txns:
        net[frm] = net.get(frm, 0) - amt
        net[to] = net.get(to, 0) + amt
    for member_id, expected in balances.items():
        assert net.get(member_id, 0) == expected


def test_simplify_debts_single_creditor_many_debtors():
    balances = {"a": 300, "b": -100, "c": -100, "d": -100}
    txns = simplify_debts(balances)

    assert len(txns) == 3
    assert all(to == "a" for _, to, _ in txns)
    assert sum(amt for _, _, amt in txns) == 300


def test_simplify_debts_no_transactions_needed():
    assert simplify_debts({"a": 0, "b": 0}) == []


def test_simplify_debts_empty():
    assert simplify_debts({}) == []


def _member(group, user_email, display_name):
    user = User(email=user_email)
    db.session.add(user)
    db.session.flush()
    m = GroupMember(group_id=group.id, user_id=user.id, display_name=display_name)
    db.session.add(m)
    db.session.flush()
    return m


def test_compute_net_balances_across_expenses(app):
    owner = User(email="owner@example.com")
    db.session.add(owner)
    db.session.flush()
    group = Group(name="Trip", currency="USD", created_by_user_id=owner.id)
    db.session.add(group)
    db.session.flush()

    a = _member(group, "a@example.com", "A")
    b = _member(group, "b@example.com", "B")

    # Expense 1: A pays 1000, split evenly -> B owes A 500
    e1 = Expense(group_id=group.id, payer_member_id=a.id, tax_cents=0, tip_cents=0, status=Expense.STATUS_FINALIZED)
    db.session.add(e1)
    db.session.flush()
    item1 = ExpenseItem(expense_id=e1.id, name="Dinner", unit_price_cents=1000, quantity=1)
    db.session.add(item1)
    db.session.flush()
    db.session.add(ItemConsumer(expense_item_id=item1.id, group_member_id=a.id))
    db.session.add(ItemConsumer(expense_item_id=item1.id, group_member_id=b.id))

    # Expense 2: B pays 600, split evenly -> A owes B 300
    e2 = Expense(group_id=group.id, payer_member_id=b.id, tax_cents=0, tip_cents=0, status=Expense.STATUS_FINALIZED)
    db.session.add(e2)
    db.session.flush()
    item2 = ExpenseItem(expense_id=e2.id, name="Groceries", unit_price_cents=600, quantity=1)
    db.session.add(item2)
    db.session.flush()
    db.session.add(ItemConsumer(expense_item_id=item2.id, group_member_id=a.id))
    db.session.add(ItemConsumer(expense_item_id=item2.id, group_member_id=b.id))

    db.session.commit()
    db.session.refresh(group)

    balances = compute_net_balances(group)

    # Net: A is owed 500 - 300 = 200; B owes 200
    assert balances[a.id] == 200
    assert balances[b.id] == -200


def test_compute_net_balances_ignores_pending_review_expenses(app):
    owner = User(email="owner2@example.com")
    db.session.add(owner)
    db.session.flush()
    group = Group(name="Trip2", currency="USD", created_by_user_id=owner.id)
    db.session.add(group)
    db.session.flush()

    a = _member(group, "a2@example.com", "A")
    _member(group, "b2@example.com", "B")

    e1 = Expense(group_id=group.id, payer_member_id=a.id, tax_cents=0, tip_cents=0, status=Expense.STATUS_PENDING_REVIEW)
    db.session.add(e1)
    db.session.flush()
    item1 = ExpenseItem(expense_id=e1.id, name="Dinner", unit_price_cents=1000, quantity=1)
    db.session.add(item1)
    db.session.commit()
    db.session.refresh(group)

    balances = compute_net_balances(group)
    assert balances == {}


def test_compute_net_balances_nets_out_settled_payments(app):
    owner = User(email="owner3@example.com")
    db.session.add(owner)
    db.session.flush()
    group = Group(name="Trip3", currency="USD", created_by_user_id=owner.id)
    db.session.add(group)
    db.session.flush()

    a = _member(group, "a3@example.com", "A")
    b = _member(group, "b3@example.com", "B")

    e1 = Expense(group_id=group.id, payer_member_id=a.id, tax_cents=0, tip_cents=0, status=Expense.STATUS_FINALIZED)
    db.session.add(e1)
    db.session.flush()
    item1 = ExpenseItem(expense_id=e1.id, name="Dinner", unit_price_cents=1000, quantity=1)
    db.session.add(item1)
    db.session.flush()
    db.session.add(ItemConsumer(expense_item_id=item1.id, group_member_id=a.id))
    db.session.add(ItemConsumer(expense_item_id=item1.id, group_member_id=b.id))

    db.session.add(
        Settlement(
            group_id=group.id,
            from_member_id=b.id,
            to_member_id=a.id,
            amount_cents=500,
            settled_at=db.func.now(),
        )
    )
    db.session.commit()
    db.session.refresh(group)

    balances = compute_net_balances(group)
    assert balances[a.id] == 0
    assert balances[b.id] == 0
