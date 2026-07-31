import io
from unittest.mock import patch

from app.extensions import db
from app.models import Expense, Group, GroupMember, User


def _login_as(client, email):
    user = User(email=email)
    db.session.add(user)
    db.session.commit()
    with client.session_transaction() as sess:
        sess["user_id"] = user.id
    return user


FAKE_RECEIPT = {
    "items": [
        {"name": "Burger", "unit_price": 12.00, "quantity": 1},
        {"name": "Fries", "unit_price": 4.00, "quantity": 1},
    ],
    "subtotal": 16.00,
    "tax": 1.60,
    "tip": 2.40,
    "total": 20.00,
    "currency": "USD",
}


def test_upload_review_finalize_and_settle_happy_path(app, client):
    payer = _login_as(client, "payer@example.com")

    resp = client.post(
        "/groups",
        data={"name": "Weekend Trip", "currency": "USD", "display_name": "Payer"},
        follow_redirects=False,
    )
    assert resp.status_code == 302
    group = Group.query.filter_by(created_by_user_id=payer.id).first()
    assert group is not None

    # A second member joins the group directly (join flow is covered by groups routes).
    friend = User(email="friend@example.com")
    db.session.add(friend)
    db.session.flush()
    friend_member = GroupMember(group_id=group.id, user_id=friend.id, display_name="Friend")
    db.session.add(friend_member)
    db.session.commit()

    with patch("app.expenses.routes.extract_receipt", return_value=FAKE_RECEIPT):
        resp = client.post(
            f"/groups/{group.id}/expenses",
            data={
                "title": "Lunch",
                "receipt": (io.BytesIO(b"fake-image-bytes"), "receipt.jpg"),
            },
            content_type="multipart/form-data",
            follow_redirects=False,
        )
    assert resp.status_code == 302
    assert "/review" in resp.headers["Location"]

    expense = Expense.query.filter_by(group_id=group.id).first()
    assert expense.status == Expense.STATUS_PENDING_REVIEW
    assert len(expense.items) == 2
    assert expense.total_cents == 2000

    resp = client.post(
        f"/groups/{group.id}/expenses/{expense.id}/review",
        data={
            "title": "Lunch",
            "payer_member_id": expense.payer_member_id,
            "item_name": ["Burger", "Fries"],
            "item_price": ["12.00", "4.00"],
            "item_quantity": ["1", "1"],
            "subtotal": "16.00",
            "tax": "1.60",
            "tip": "2.40",
            "total": "20.00",
        },
    )
    assert resp.status_code == 302

    resp = client.post(f"/groups/{group.id}/expenses/{expense.id}/finalize")
    assert resp.status_code == 302
    db.session.refresh(expense)
    assert expense.status == Expense.STATUS_FINALIZED

    payer_member = GroupMember.query.filter_by(group_id=group.id, user_id=payer.id).first()

    for item in expense.items:
        for member_id in (payer_member.id, friend_member.id):
            client.post(
                f"/groups/{group.id}/expenses/{expense.id}/items/{item.id}/consumers/{member_id}/toggle"
            )

    resp = client.get(f"/groups/{group.id}/settlement")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    # 20.00 split evenly between 2 members -> friend owes payer $10.00
    assert "10.00" in body
