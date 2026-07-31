from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from flask import abort, flash, redirect, render_template, request, url_for

from app.auth.routes import login_required
from app.extensions import db
from app.expenses import bp
from app.groups.routes import require_membership
from app.models import Expense, ExpenseItem, Group, GroupMember, ItemConsumer
from app.services.allocation import allocate_expense
from app.services.claude_vision import ReceiptExtractionError, extract_receipt
from app.services.storage import read_image_bytes_and_media_type, save_receipt_image

SPARE_ROWS = 5


def to_cents(value) -> int:
    try:
        d = Decimal(str(value).strip() or "0")
    except InvalidOperation:
        d = Decimal("0")
    return int(d.scaleb(2).to_integral_value(rounding=ROUND_HALF_UP))


def cents_to_str(cents: int) -> str:
    return f"{cents / 100:.2f}"


def _load_expense(group_id, expense_id):
    group = Group.query.get_or_404(group_id)
    member = require_membership(group)
    expense = Expense.query.filter_by(id=expense_id, group_id=group.id).first_or_404()
    return group, member, expense


@bp.route("/groups/<group_id>/expenses/new")
@login_required
def new(group_id):
    group = Group.query.get_or_404(group_id)
    require_membership(group)
    return render_template("expenses/new.html", group=group)


@bp.route("/groups/<group_id>/expenses", methods=["POST"])
@login_required
def create(group_id):
    group = Group.query.get_or_404(group_id)
    member = require_membership(group)

    file = request.files.get("receipt")
    if file is None or file.filename == "":
        flash("Choose a receipt photo to upload.")
        return redirect(url_for("expenses.new", group_id=group.id))

    image_bytes, media_type = read_image_bytes_and_media_type(file)
    receipt_url = save_receipt_image(file)

    expense = Expense(
        group_id=group.id,
        payer_member_id=member.id,
        title=request.form.get("title", "Receipt").strip() or "Receipt",
        receipt_image_url=receipt_url,
        status=Expense.STATUS_PENDING_REVIEW,
    )
    db.session.add(expense)
    db.session.flush()

    try:
        data = extract_receipt(image_bytes, media_type)
        for item in data.get("items", []):
            db.session.add(
                ExpenseItem(
                    expense_id=expense.id,
                    name=str(item.get("name", "Item"))[:255],
                    unit_price_cents=to_cents(item.get("unit_price", 0)),
                    quantity=max(1, int(item.get("quantity", 1) or 1)),
                )
            )
        expense.subtotal_cents = to_cents(data.get("subtotal", 0))
        expense.tax_cents = to_cents(data.get("tax", 0))
        expense.tip_cents = to_cents(data.get("tip", 0))
        expense.total_cents = to_cents(data.get("total", 0))
    except ReceiptExtractionError as exc:
        flash(f"Couldn't auto-read the receipt ({exc}). Enter the items manually below.")

    db.session.commit()
    return redirect(url_for("expenses.review", group_id=group.id, expense_id=expense.id))


@bp.route("/groups/<group_id>/expenses/<expense_id>/review")
@login_required
def review(group_id, expense_id):
    group, member, expense = _load_expense(group_id, expense_id)
    if expense.status != Expense.STATUS_PENDING_REVIEW:
        return redirect(url_for("expenses.detail", group_id=group.id, expense_id=expense.id))

    spare_rows = range(SPARE_ROWS)
    return render_template(
        "expenses/review.html",
        group=group,
        expense=expense,
        spare_rows=spare_rows,
        cents_to_str=cents_to_str,
    )


@bp.route("/groups/<group_id>/expenses/<expense_id>/review", methods=["POST"])
@login_required
def review_save(group_id, expense_id):
    group, member, expense = _load_expense(group_id, expense_id)
    if expense.status != Expense.STATUS_PENDING_REVIEW:
        abort(400)

    names = request.form.getlist("item_name")
    prices = request.form.getlist("item_price")
    quantities = request.form.getlist("item_quantity")

    for item in list(expense.items):
        db.session.delete(item)

    for name, price, qty in zip(names, prices, quantities):
        name = name.strip()
        if not name:
            continue
        db.session.add(
            ExpenseItem(
                expense_id=expense.id,
                name=name[:255],
                unit_price_cents=to_cents(price),
                quantity=max(1, int(qty or 1)),
            )
        )

    expense.title = request.form.get("title", expense.title).strip() or expense.title
    expense.subtotal_cents = to_cents(request.form.get("subtotal", "0"))
    expense.tax_cents = to_cents(request.form.get("tax", "0"))
    expense.tip_cents = to_cents(request.form.get("tip", "0"))
    expense.total_cents = to_cents(request.form.get("total", "0"))

    payer_id = request.form.get("payer_member_id")
    if payer_id and GroupMember.query.filter_by(id=payer_id, group_id=group.id).first():
        expense.payer_member_id = payer_id

    db.session.commit()
    return redirect(url_for("expenses.review", group_id=group.id, expense_id=expense.id))


@bp.route("/groups/<group_id>/expenses/<expense_id>/finalize", methods=["POST"])
@login_required
def finalize(group_id, expense_id):
    group, member, expense = _load_expense(group_id, expense_id)
    if expense.status != Expense.STATUS_PENDING_REVIEW:
        abort(400)
    if not expense.items:
        flash("Add at least one item before finalizing.")
        return redirect(url_for("expenses.review", group_id=group.id, expense_id=expense.id))

    expense.status = Expense.STATUS_FINALIZED
    db.session.commit()
    return redirect(url_for("expenses.detail", group_id=group.id, expense_id=expense.id))


@bp.route("/groups/<group_id>/expenses/<expense_id>")
@login_required
def detail(group_id, expense_id):
    group, member, expense = _load_expense(group_id, expense_id)
    if expense.status == Expense.STATUS_PENDING_REVIEW:
        return redirect(url_for("expenses.review", group_id=group.id, expense_id=expense.id))

    consumer_map = {
        (c.expense_item_id, c.group_member_id) for item in expense.items for c in item.consumers
    }
    result = allocate_expense(expense)

    return render_template(
        "expenses/detail.html",
        group=group,
        expense=expense,
        members=group.members,
        consumer_map=consumer_map,
        member_owed_cents=result.member_owed_cents,
        unassigned_item_ids=set(result.unassigned_item_ids),
        cents_to_str=cents_to_str,
    )


@bp.route(
    "/groups/<group_id>/expenses/<expense_id>/items/<item_id>/consumers/<target_member_id>/toggle",
    methods=["POST"],
)
@login_required
def toggle_consumer(group_id, expense_id, item_id, target_member_id):
    group, member, expense = _load_expense(group_id, expense_id)
    if expense.status != Expense.STATUS_FINALIZED:
        abort(400)

    item = ExpenseItem.query.filter_by(id=item_id, expense_id=expense.id).first_or_404()
    target = GroupMember.query.filter_by(id=target_member_id, group_id=group.id).first_or_404()

    existing = ItemConsumer.query.filter_by(
        expense_item_id=item.id, group_member_id=target.id
    ).first()
    if existing:
        db.session.delete(existing)
    else:
        db.session.add(ItemConsumer(expense_item_id=item.id, group_member_id=target.id))
    db.session.commit()

    if request.headers.get("HX-Request"):
        consumer_map = {
            (c.expense_item_id, c.group_member_id)
            for it in expense.items
            for c in it.consumers
        }
        result = allocate_expense(expense)
        return render_template(
            "expenses/_item_table.html",
            group=group,
            expense=expense,
            members=group.members,
            consumer_map=consumer_map,
            member_owed_cents=result.member_owed_cents,
            unassigned_item_ids=set(result.unassigned_item_ids),
            cents_to_str=cents_to_str,
        )

    return redirect(url_for("expenses.detail", group_id=group.id, expense_id=expense.id))
