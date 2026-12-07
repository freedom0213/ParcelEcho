from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.auth.models import Account
from app.auth.service import hash_password
from app.logistics.signature import SignatureEvidence
from app.orders.models import Order
from demo.tracking import seed_tracking

DEMO_PASSWORD = "ParcelDemo123"
ACCOUNTS = [
    ("buyer01", "林禾", "buyer"),
    ("buyer02", "周予", "buyer"),
    ("support01", "客服小舟", "support"),
]
# 单号、买家、商品、规格、数量、总分、日期、状态、运单号。
ORDERS = [
    ("PE-1001", "buyer01", "便携手冲咖啡壶", "砂岩白 · 600 mL", 1, 15900, "2026-12-01", "运输中", "YD-5308"),
    ("PE-1002", "buyer01", "方格手帐本", "雾蓝 · A5", 2, 5800, "2026-11-29", "待取件", "YD-5311"),
    ("PE-1003", "buyer01", "保温随行杯", "岩灰 · 450 mL", 1, 6900, "2026-11-28", "运输中", "YD-5316"),
    ("PE-1004", "buyer01", "桌面收纳盒", "雾白 · 中号", 1, 3900, "2026-11-27", "已签收", "YD-5320"),
    ("PE-1005", "buyer01", "折叠旅行袋", "海军蓝 · 24 L", 1, 8900, "2026-11-26", "运输异常", "YD-5328"),
    ("PE-2001", "buyer02", "帆布通勤包", "深橄榄 · 中号", 1, 8900, "2026-11-30", "已签收", "YD-6102"),
]


def seed_demo(db: Session) -> None:
    """在同一事务中补齐固定样例，重启保留已有业务数据。"""
    for username, name, role in ACCOUNTS:
        if db.scalar(select(Account.id).where(Account.username == username)) is None:
            db.execute(insert(Account).values(username=username, display_name=name, role=role,
                       password_hash=hash_password(DEMO_PASSWORD)).on_conflict_do_nothing())
    users = dict(db.execute(select(Account.username, Account.id)).all())
    for number, username, product, spec, qty, cents, date, status, waybill in ORDERS:
        db.execute(insert(Order).values(
            number=number, buyer_id=users[username], product=product, specification=spec,
            quantity=qty, total_cents=cents, ordered_on=date, status=status,
            carrier="回音速递（模拟）", tracking_number=waybill,
        ).on_conflict_do_nothing())
    seed_tracking(db)
    # PE-1001 的代收扫描没有对应入库回执，PE-1002 有。二者可演示不同调查结果。
    evidence = (
        ("PE-1002", 4, "station_intake", "ST-5311-04", "星河驿站", "该运单已入库，驿站状态为待取件。"),
        ("PE-1002", 5, "pickup", "ST-5311-05", "星河驿站", "该运单有取件登记。"),
        ("PE-2001", 5, "pickup", "ST-6102-05", "星河驿站", "该运单有取件登记，暂无可核对取件人身份的凭证。"),
    )
    for number, sequence, kind, evidence_id, location, summary in evidence:
        db.execute(insert(SignatureEvidence).values(
            order_number=number, scan_sequence=sequence, kind=kind,
            evidence_id=evidence_id, location=location, summary=summary,
        ).on_conflict_do_nothing())
    db.commit()
