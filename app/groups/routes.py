from flask import abort, flash, g, redirect, render_template, request, url_for

from app.auth.routes import login_required
from app.extensions import db
from app.groups import bp
from app.models import Group, GroupMember


def get_membership(group: Group, user) -> GroupMember | None:
    if user is None:
        return None
    return GroupMember.query.filter_by(group_id=group.id, user_id=user.id).first()


def require_membership(group: Group) -> GroupMember:
    member = get_membership(group, g.user)
    if member is None:
        abort(403)
    return member


@bp.route("/")
@login_required
def index():
    memberships = (
        GroupMember.query.filter_by(user_id=g.user.id)
        .join(Group)
        .order_by(Group.created_at.desc())
        .all()
    )
    return render_template("groups/index.html", memberships=memberships)


@bp.route("/groups", methods=["POST"])
@login_required
def create():
    name = request.form.get("name", "").strip()
    currency = request.form.get("currency", "USD").strip().upper()[:3] or "USD"
    display_name = request.form.get("display_name", "").strip()

    if not name or not display_name:
        flash("Group name and your display name are both required.")
        return redirect(url_for("groups.index"))

    group = Group(name=name, currency=currency, created_by_user_id=g.user.id)
    db.session.add(group)
    db.session.flush()

    member = GroupMember(group_id=group.id, user_id=g.user.id, display_name=display_name)
    db.session.add(member)
    db.session.commit()

    return redirect(url_for("groups.dashboard", group_id=group.id))


@bp.route("/g/<join_token>")
def join_landing(join_token):
    group = Group.query.filter_by(join_token=join_token).first_or_404()

    if g.user is None:
        return redirect(url_for("auth.login", next=request.path))

    member = get_membership(group, g.user)
    if member is not None:
        return redirect(url_for("groups.dashboard", group_id=group.id))

    return render_template("groups/join.html", group=group)


@bp.route("/g/<join_token>/join", methods=["POST"])
@login_required
def join_confirm(join_token):
    group = Group.query.filter_by(join_token=join_token).first_or_404()
    display_name = request.form.get("display_name", "").strip()

    if not display_name:
        flash("Enter a display name so people know who you are.")
        return redirect(url_for("groups.join_landing", join_token=join_token))

    existing = get_membership(group, g.user)
    if existing is None:
        member = GroupMember(group_id=group.id, user_id=g.user.id, display_name=display_name)
        db.session.add(member)
        db.session.commit()

    return redirect(url_for("groups.dashboard", group_id=group.id))


@bp.route("/groups/<group_id>")
@login_required
def dashboard(group_id):
    group = Group.query.get_or_404(group_id)
    require_membership(group)

    expenses = sorted(group.expenses, key=lambda e: e.created_at, reverse=True)
    join_url = url_for("groups.join_landing", join_token=group.join_token, _external=True)

    return render_template(
        "groups/dashboard.html", group=group, expenses=expenses, join_url=join_url
    )
