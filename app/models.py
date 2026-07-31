import secrets
import uuid

from app.extensions import db


def _uuid():
    return str(uuid.uuid4())


def _token():
    return secrets.token_urlsafe(16)


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.String(36), primary_key=True, default=_uuid)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    created_at = db.Column(db.DateTime, server_default=db.func.now())

    memberships = db.relationship("GroupMember", back_populates="user")


class OtpCode(db.Model):
    __tablename__ = "otp_codes"

    id = db.Column(db.String(36), primary_key=True, default=_uuid)
    email = db.Column(db.String(255), nullable=False, index=True)
    code_hash = db.Column(db.String(128), nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False)
    consumed_at = db.Column(db.DateTime, nullable=True)
    attempts = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(db.DateTime, server_default=db.func.now())


class Group(db.Model):
    __tablename__ = "groups"

    id = db.Column(db.String(36), primary_key=True, default=_uuid)
    name = db.Column(db.String(255), nullable=False)
    currency = db.Column(db.String(3), nullable=False, default="USD")
    created_by_user_id = db.Column(db.String(36), db.ForeignKey("users.id"), nullable=False)
    join_token = db.Column(db.String(64), unique=True, nullable=False, default=_token)
    created_at = db.Column(db.DateTime, server_default=db.func.now())

    members = db.relationship("GroupMember", back_populates="group", cascade="all, delete-orphan")
    expenses = db.relationship("Expense", back_populates="group", cascade="all, delete-orphan")


class GroupMember(db.Model):
    __tablename__ = "group_members"
    __table_args__ = (db.UniqueConstraint("group_id", "user_id", name="uq_group_user"),)

    id = db.Column(db.String(36), primary_key=True, default=_uuid)
    group_id = db.Column(db.String(36), db.ForeignKey("groups.id"), nullable=False)
    user_id = db.Column(db.String(36), db.ForeignKey("users.id"), nullable=False)
    display_name = db.Column(db.String(255), nullable=False)
    joined_at = db.Column(db.DateTime, server_default=db.func.now())

    group = db.relationship("Group", back_populates="members")
    user = db.relationship("User", back_populates="memberships")


class Expense(db.Model):
    __tablename__ = "expenses"

    STATUS_PENDING_REVIEW = "pending_review"
    STATUS_FINALIZED = "finalized"

    id = db.Column(db.String(36), primary_key=True, default=_uuid)
    group_id = db.Column(db.String(36), db.ForeignKey("groups.id"), nullable=False)
    payer_member_id = db.Column(db.String(36), db.ForeignKey("group_members.id"), nullable=False)
    title = db.Column(db.String(255), nullable=False, default="Receipt")
    receipt_image_url = db.Column(db.String(1024), nullable=True)
    subtotal_cents = db.Column(db.Integer, nullable=False, default=0)
    tax_cents = db.Column(db.Integer, nullable=False, default=0)
    tip_cents = db.Column(db.Integer, nullable=False, default=0)
    total_cents = db.Column(db.Integer, nullable=False, default=0)
    status = db.Column(db.String(32), nullable=False, default=STATUS_PENDING_REVIEW)
    created_at = db.Column(db.DateTime, server_default=db.func.now())

    group = db.relationship("Group", back_populates="expenses")
    payer = db.relationship("GroupMember")
    items = db.relationship("ExpenseItem", back_populates="expense", cascade="all, delete-orphan")


class ExpenseItem(db.Model):
    __tablename__ = "expense_items"

    id = db.Column(db.String(36), primary_key=True, default=_uuid)
    expense_id = db.Column(db.String(36), db.ForeignKey("expenses.id"), nullable=False)
    name = db.Column(db.String(255), nullable=False)
    unit_price_cents = db.Column(db.Integer, nullable=False, default=0)
    quantity = db.Column(db.Integer, nullable=False, default=1)

    expense = db.relationship("Expense", back_populates="items")
    consumers = db.relationship(
        "ItemConsumer", back_populates="item", cascade="all, delete-orphan"
    )

    @property
    def total_cents(self):
        return self.unit_price_cents * self.quantity


class ItemConsumer(db.Model):
    __tablename__ = "item_consumers"
    __table_args__ = (
        db.UniqueConstraint("expense_item_id", "group_member_id", name="uq_item_member"),
    )

    id = db.Column(db.String(36), primary_key=True, default=_uuid)
    expense_item_id = db.Column(db.String(36), db.ForeignKey("expense_items.id"), nullable=False)
    group_member_id = db.Column(db.String(36), db.ForeignKey("group_members.id"), nullable=False)
    share_weight = db.Column(db.Integer, nullable=False, default=1)

    item = db.relationship("ExpenseItem", back_populates="consumers")
    member = db.relationship("GroupMember")


class Settlement(db.Model):
    __tablename__ = "settlements"

    id = db.Column(db.String(36), primary_key=True, default=_uuid)
    group_id = db.Column(db.String(36), db.ForeignKey("groups.id"), nullable=False)
    from_member_id = db.Column(db.String(36), db.ForeignKey("group_members.id"), nullable=False)
    to_member_id = db.Column(db.String(36), db.ForeignKey("group_members.id"), nullable=False)
    amount_cents = db.Column(db.Integer, nullable=False)
    settled_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, server_default=db.func.now())

    from_member = db.relationship("GroupMember", foreign_keys=[from_member_id])
    to_member = db.relationship("GroupMember", foreign_keys=[to_member_id])
