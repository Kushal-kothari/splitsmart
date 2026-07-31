from datetime import datetime

from flask import redirect, render_template, request, url_for

from app.auth.routes import login_required
from app.expenses.routes import cents_to_str, to_cents
from app.extensions import db
from app.groups.routes import require_membership
from app.models import Group, GroupMember, Settlement
from app.settlements import bp
from app.services.settlement import compute_net_balances, simplify_debts


@bp.route("/groups/<group_id>/settlement")
@login_required
def summary(group_id):
    group = Group.query.get_or_404(group_id)
    require_membership(group)

    names = {m.id: m.display_name for m in group.members}
    balances = compute_net_balances(group)
    transactions = simplify_debts(balances)

    history = (
        Settlement.query.filter_by(group_id=group.id)
        .filter(Settlement.settled_at.isnot(None))
        .order_by(Settlement.settled_at.desc())
        .all()
    )

    return render_template(
        "settlements/summary.html",
        group=group,
        names=names,
        balances=balances,
        transactions=transactions,
        history=history,
        cents_to_str=cents_to_str,
    )


@bp.route("/groups/<group_id>/settlement/mark-paid", methods=["POST"])
@login_required
def mark_paid(group_id):
    group = Group.query.get_or_404(group_id)
    require_membership(group)

    from_id = request.form.get("from_member_id")
    to_id = request.form.get("to_member_id")
    amount = request.form.get("amount")

    from_member = GroupMember.query.filter_by(id=from_id, group_id=group.id).first()
    to_member = GroupMember.query.filter_by(id=to_id, group_id=group.id).first()

    if from_member and to_member:
        db.session.add(
            Settlement(
                group_id=group.id,
                from_member_id=from_member.id,
                to_member_id=to_member.id,
                amount_cents=to_cents(amount),
                settled_at=datetime.utcnow(),
            )
        )
        db.session.commit()

    return redirect(url_for("settlements.summary", group_id=group.id))
