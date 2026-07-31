from app.extensions import db
from app.models import Expense, ExpenseItem, Group, GroupMember, ItemConsumer, User
from app.services.allocation import allocate_expense, split_amount_cents


def test_split_amount_cents_even():
    assert split_amount_cents(300, [1, 1, 1]) == [100, 100, 100]


def test_split_amount_cents_remainder_goes_to_largest_fraction():
    # 100 / 3 = 33.33 each; the extra cent goes to one bucket, total still sums to 100.
    result = split_amount_cents(100, [1, 1, 1])
    assert sum(result) == 100
    assert sorted(result) == [33, 33, 34]


def test_split_amount_cents_weighted():
    result = split_amount_cents(100, [1, 3])
    assert sum(result) == 100
    assert result == [25, 75]


def test_split_amount_cents_zero_weights():
    assert split_amount_cents(100, [0, 0]) == [0, 0]


def test_split_amount_cents_empty():
    assert split_amount_cents(100, []) == []


def _make_group_with_members(n=2):
    owner = User(email="owner@example.com")
    db.session.add(owner)
    db.session.flush()
    group = Group(name="Trip", currency="USD", created_by_user_id=owner.id)
    db.session.add(group)
    db.session.flush()
    members = []
    for i in range(n):
        user = User(email=f"member{i}@example.com")
        db.session.add(user)
        db.session.flush()
        m = GroupMember(group_id=group.id, user_id=user.id, display_name=f"Member{i}")
        db.session.add(m)
        members.append(m)
    db.session.flush()
    return group, members


def test_allocate_expense_even_split_with_tax_and_tip(app):
    group, members = _make_group_with_members(2)
    a, b = members

    expense = Expense(
        group_id=group.id,
        payer_member_id=a.id,
        subtotal_cents=1000,
        tax_cents=100,
        tip_cents=200,
        total_cents=1300,
        status=Expense.STATUS_FINALIZED,
    )
    db.session.add(expense)
    db.session.flush()

    item = ExpenseItem(expense_id=expense.id, name="Pizza", unit_price_cents=1000, quantity=1)
    db.session.add(item)
    db.session.flush()

    db.session.add(ItemConsumer(expense_item_id=item.id, group_member_id=a.id))
    db.session.add(ItemConsumer(expense_item_id=item.id, group_member_id=b.id))
    db.session.commit()
    db.session.refresh(expense)

    result = allocate_expense(expense)

    assert result.is_fully_assigned
    assert sum(result.member_owed_cents.values()) == 1300
    assert result.member_owed_cents[a.id] == 650
    assert result.member_owed_cents[b.id] == 650


def test_allocate_expense_unassigned_item(app):
    group, members = _make_group_with_members(1)
    (a,) = members

    expense = Expense(
        group_id=group.id, payer_member_id=a.id, tax_cents=0, tip_cents=0, status=Expense.STATUS_FINALIZED
    )
    db.session.add(expense)
    db.session.flush()

    item = ExpenseItem(expense_id=expense.id, name="Fries", unit_price_cents=500, quantity=1)
    db.session.add(item)
    db.session.commit()
    db.session.refresh(expense)

    result = allocate_expense(expense)

    assert not result.is_fully_assigned
    assert item.id in result.unassigned_item_ids
    assert result.member_owed_cents == {}


def test_allocate_expense_proration_proportional_to_item_share(app):
    group, members = _make_group_with_members(2)
    a, b = members

    expense = Expense(
        group_id=group.id,
        payer_member_id=a.id,
        tax_cents=100,
        tip_cents=0,
        status=Expense.STATUS_FINALIZED,
    )
    db.session.add(expense)
    db.session.flush()

    # a's item costs 3x b's item, so a should absorb 3x the tax.
    item_a = ExpenseItem(expense_id=expense.id, name="Steak", unit_price_cents=900, quantity=1)
    item_b = ExpenseItem(expense_id=expense.id, name="Soup", unit_price_cents=300, quantity=1)
    db.session.add_all([item_a, item_b])
    db.session.flush()

    db.session.add(ItemConsumer(expense_item_id=item_a.id, group_member_id=a.id))
    db.session.add(ItemConsumer(expense_item_id=item_b.id, group_member_id=b.id))
    db.session.commit()
    db.session.refresh(expense)

    result = allocate_expense(expense)

    assert result.member_owed_cents[a.id] == 975  # 900 + 75% of 100
    assert result.member_owed_cents[b.id] == 325  # 300 + 25% of 100
    assert sum(result.member_owed_cents.values()) == 1300
