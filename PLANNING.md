# SplitSmart — Design Document

## 1. Purpose

Item-level group expense splitting app. Dual purpose:
- **Real usage**: friends actually use it after restaurant visits, trips, grocery runs, house parties.
- **Resume/interview showcase**: design depth, explicit trade-offs, and defensible decisions matter as much as working code.

Same design-first approach as the rate-limiter and orchestration-engine projects: this document is locked/validated before implementation starts.

## 2. Core Flow (v1)

1. User signs in via email OTP (passwordless).
2. User creates a group (name, currency).
3. Creator shares an invite link; friends open it, verify their own email via OTP, and become group members.
4. Any group member uploads a receipt photo for an expense they paid for.
5. Claude vision API extracts line items, tax, tip, subtotal, total as structured JSON.
6. Uploader reviews/edits the extracted items (AI output is a draft, not ground truth).
7. Members open the group and mark which items they consumed; shared items split among selected consumers.
8. App computes each member's share (item cost + prorated tax/tip) per expense.
9. Balances aggregate across all expenses in the group into a net ledger per member pair.
10. A debt-simplification pass reduces the ledger to a minimal set of "who pays whom" transactions.
11. Group has a shareable settlement summary page; members can mark a settlement as paid.

## 3. Locked Decisions

| Area | Decision | Alternative considered | Why this one |
|---|---|---|---|
| Backend | Python + Flask | Django, FastAPI | User's strongest stack; fastest to build a defensible demo in |
| Frontend | Server-rendered Jinja2 + htmx | React SPA | Stays in Flask comfort zone; no separate build/deploy/CORS; htmx partial updates are enough for live item-selection UI |
| Database | PostgreSQL via SQLAlchemy + Alembic | SQLite | Real concurrent multi-user usage (friends selecting items simultaneously); migrations are an interview-relevant skill to show |
| Auth | Passwordless email OTP for everyone | Password auth, no-auth link-only | User-specified; ties item selections to a verified identity, which matters once money is owed |
| Receipt extraction | Claude vision API, structured (tool-use) JSON output | Tesseract OCR + custom parser | Simpler, more accurate, less brittle; OCR-only was considered but rejected as more "systems work" for less payoff given time budget |
| Expense scope | Multiple receipts per group, running balances (Splitwise-style) | One receipt per group | User chose this; makes the debt-simplification algorithm meaningful and is the realistic use case (a trip has many expenses) |
| Item split | Even split among selected consumers (v1) | Weighted/percentage shares | Simpler UI and algorithm for v1; weighting deferred to v1.1 |
| Deployment | Render/Railway/Fly.io, real public URL + managed Postgres | Local docker-compose only | Friends need a real link to actually use it |

## 4. Data Model

```
users            (id, email, created_at)
otp_codes        (id, email, code_hash, expires_at, consumed_at, attempts)
groups           (id, name, currency, created_by_user_id, join_token, created_at)
group_members    (id, group_id, user_id, display_name, joined_at)   -- unique(group_id, user_id)
expenses         (id, group_id, payer_member_id, receipt_image_url, subtotal, tax, tip, total,
                   status[pending_review|finalized], created_at)
expense_items    (id, expense_id, name, unit_price, quantity)
item_consumers   (id, expense_item_id, group_member_id, share_weight default 1)  -- v1: weight always 1
settlements      (id, group_id, from_member_id, to_member_id, amount, settled_at nullable)
```

`otp_codes` stores a hash, not the raw code; short expiry (10 min); attempt-limited to block brute force.

## 5. Key Algorithms

**Per-expense allocation:**
For each expense item, split `unit_price * quantity` evenly among its selected consumers. Sum each member's item shares to get their pre-tax subtotal for that expense. Prorate `tax` and `tip` across members proportionally to each member's share of the expense subtotal. `member_owed = item_shares + (member_subtotal_share / expense_subtotal) * (tax + tip)`.

**Cross-expense netting → minimal settlement:**
Aggregate all `member_owed` amounts across every expense in the group into a signed net balance per member (positive = owed money, negative = owes money). Then run the standard **greedy debt-simplification algorithm**: repeatedly match the largest creditor against the largest debtor, settle the smaller of the two amounts, repeat until all balances are ~0. This is O(n log n) with a max-heap and is the same approach used by Splitwise-style apps.

Worth stating explicitly in interviews: the *true* minimum-transaction-count problem is NP-hard (related to subset-sum); the greedy heap approach is a well-known practical approximation, not a provably optimal solution. Document this trade-off rather than overclaiming optimality.

## 6. Receipt Extraction Contract

Claude vision call returns a fixed JSON schema via tool-use/structured output:
```
{
  "items": [{ "name": str, "unit_price": number, "quantity": number }],
  "subtotal": number,
  "tax": number,
  "tip": number,
  "total": number,
  "currency": str
}
```
Low temperature, single-shot call. Result is always shown as an editable form before it's saved — never auto-finalized. On parse/extraction failure, uploader gets a blank editable form instead of a hard error.

## 7. Non-Goals (v1)

- Any payment integration or links (no Venmo/PayPal/Stripe, not even convenience links) — the app only shows who owes whom, settling up happens outside the app
- Multi-currency conversion within a group
- Weighted/percentage item splits (deferred to v1.1)
- Recurring/subscription expenses
- Native mobile app
- Roles/permissions beyond "group member" (no admin tiers)
- Provably-optimal (vs. greedy) debt simplification

## 8. Testing Strategy (minimal, per user preference)

Priority given to the logic most likely to have subtle bugs and most load-bearing for correctness (money math):
- Unit tests: even-split allocation, tax/tip proration, greedy debt-simplification (including edge cases: exact zero-sum, single creditor/many debtors, rounding)
- Unit tests: OTP generation/hashing/expiry/attempt-limiting
- One integration test: upload → extraction → edit → finalize → balance calculation happy path
- Basic CI: lint + unit tests on push (GitHub Actions)
- No enforced coverage target, no E2E/browser tests for v1

## 9. Open Assumptions to Validate

These are not yet locked — flagging before treating them as settled:

1. **Object storage for receipt images** — assumed S3-compatible storage (e.g. Cloudflare R2 free tier) rather than storing image blobs in Postgres. Need to confirm provider/account access.
2. **Email delivery for OTP** — assumed a transactional email API (e.g. Resend) over raw Gmail SMTP, since SMTP has deliverability/rate issues in production. Need an account/API key.
3. **Who can upload a receipt / be marked as payer** — assumed any group member, not just the group creator.
4. **"Mark as settled"** — assumed included, since without it the running-balance model never resets and the settlement summary becomes historical rather than actionable. Confirm this is wanted for v1 rather than v1.1.
5. Rounding policy for money math (integer cents vs decimal) — will use integer cents internally to avoid float drift; flagging so it's an explicit decision, not a default nobody looked at.

## 10. Milestones (draft — not started)

- M0: repo scaffold, Flask app factory, Postgres + Alembic wired, deploy pipeline to host, CI skeleton
- M1: OTP auth (request/verify), session handling, user model
- M2: group create/join via invite link, membership
- M3: receipt upload + Claude vision extraction + editable review form
- M4: item-consumer selection UI (htmx), per-expense allocation math + tests
- M5: cross-expense net ledger + greedy debt simplification + tests
- M6: settlement summary page (shareable), mark-as-settled
- M7: polish, deploy hardening, README/demo script for interview walkthrough

No code has been written yet. Milestones are sequencing only, not a commitment to start building.
