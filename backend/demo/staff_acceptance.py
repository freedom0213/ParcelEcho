"""Run the consolidated staff test environment on a local-only port."""

import json
import os
from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path
from secrets import token_urlsafe

import uvicorn
from fastapi import Request
from fastapi.responses import RedirectResponse
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import Account
from app.auth.service import hash_password
from app.knowledge.models import KnowledgeDocument
from app.knowledge.service import import_document, publish_version, read_upload
from app.logistics.models import Parcel, ParcelScan
from app.main import BACKEND, create_app
from app.orders.models import Order
from app.tickets.models import Ticket, TicketEvent, TicketForm, TicketParcel

DB = BACKEND / "data" / "staff-acceptance.db"
CREDENTIALS = BACKEND / "data" / "staff-acceptance-accounts.json"
PORT = 8782


def accounts(db: Session) -> tuple[Account, Account]:
    """Create dedicated test accounts without resetting passwords on restart."""
    if not CREDENTIALS.exists():
        CREDENTIALS.write_text(json.dumps({
            "support01": "Desk-" + token_urlsafe(12),
            "dev-admin": "Admin-" + token_urlsafe(12),
        }, indent=2), encoding="utf-8")
    passwords = json.loads(CREDENTIALS.read_text(encoding="utf-8"))
    support = db.scalar(select(Account).where(Account.username == "support01"))
    admin = db.scalar(select(Account).where(Account.username == "dev-admin"))
    if admin is None:
        support.password_hash = hash_password(passwords["support01"])
        admin = Account(username="dev-admin", display_name="开发管理员", role="admin",
                        password_hash=hash_password(passwords["dev-admin"]))
        db.add(admin)
        db.commit()
    return support, admin


def seed_queue(db: Session, support: Account) -> None:
    """Create 74 linked shipments and 80 tickets alongside the six standard demo orders."""
    buyers = list(db.scalars(select(Account.id).where(Account.role == "buyer").order_by(Account.id)))
    products = ["无线耳机", "折叠露营椅", "磨砂玻璃杯", "双肩电脑包", "手冲咖啡壶", "亚麻床品四件套",
                "保温随行杯", "可调光阅读灯", "机械键盘", "陶瓷茶具"]
    statuses = ["运输中", "待取件", "已签收", "运输异常", "派送中", "已揽收"]
    ticket_states = ["待核实", "核实中", "待买家确认", "待买家补充", "已解决", "已关闭", "核实中"]
    questions = ["包裹一直没有更新运输记录", "包裹到了，取件码没有收到", "显示已签收，但没有收到包裹",
                 "物流显示异常，请帮忙核对", "派送时间可以调整吗", "想确认当前包裹的位置"]
    now = datetime.now().astimezone()
    for i in range(74):
        number = f"PE-QA-{i + 1001}"
        if db.get(Order, number) is not None:
            continue
        occurred = now - timedelta(minutes=18 + i * 53)
        waybill = f"QA-{60000 + i}"
        shipping = statuses[i % len(statuses)]
        product = products[i % len(products)]
        carrier = ["回音速递", "星河物流", "远航快运"][i % 3] + "（验收）"
        db.add(Order(number=number, buyer_id=buyers[i % len(buyers)], product=product,
                     specification="标准款", quantity=1, total_cents=3900 + i * 100,
                     ordered_on=occurred.date().isoformat(), status=shipping,
                     carrier=carrier, tracking_number=waybill))
        db.flush()
        parcel = db.scalar(select(Parcel).where(Parcel.order_number == number))
        if parcel is None:
            parcel = Parcel(order_number=number, tracking_number=waybill, status=shipping, carrier=carrier)
            db.add(parcel)
        parcel.legacy = False
        db.flush()
        locations = [("上海发货仓", 121.47, 31.23), ("苏州分拨中心", 120.58, 31.30), ("南京配送站", 118.79, 32.06)]
        for seq, (place, lng, lat) in enumerate(locations, 1):
            step = "已揽收" if seq == 1 else "运输中" if seq == 2 else shipping
            db.add(ParcelScan(parcel_id=parcel.id, sequence=seq, status=step, location=place,
                             longitude=lng, latitude=lat, source=carrier, description=f"{place} · {step}",
                             occurred_at=(occurred - timedelta(hours=4 - seq)).isoformat()))
            if shipping == "已揽收":
                break
        for variant in range(2 if i < 6 else 1):
            status = ticket_states[(i + variant) % len(ticket_states)]
            title = "补充核对：" + product if variant else questions[i % len(questions)]
            ticket = Ticket(order_number=number, status=status,
                            priority=["高", "普通", "普通", "低"][i % 4],
                            assignee_id=None if status == "待核实" else support.id)
            db.add(ticket)
            db.flush()
            db.add_all([TicketParcel(ticket_id=ticket.id, parcel_id=parcel.id),
                        TicketForm(ticket_id=ticket.id, title=title,
                                   issue_type="签收核实" if i % 6 == 2 else "物流异常")])
            events = [("submitted", "买家提交了服务工单。"), ("buyer_message", title)]
            if status != "待核实":
                events.append(("started", "客服正在核实包裹情况。"))
            outcome = {"待买家确认": ("completed", "请确认包裹是否已收到。"),
                       "待买家补充": ("reply", "请补充物流异常情况。"),
                       "已解决": ("resolved", "买家已确认解决。"), "已关闭": ("closed", "工单已关闭。")}
            if status in outcome:
                events.append(outcome[status])
            if status == "核实中" and i < 12:
                events.append(("buyer_message", "补充说明：我已经核对过运单号和取件记录。"))
            for order, (kind, message) in enumerate(events):
                stamp = occurred + timedelta(minutes=order)
                db.add(TicketEvent(ticket_id=ticket.id, kind=kind, text=message, occurred_at=stamp.isoformat()))
    db.commit()


def seed_knowledge(db: Session, admin: Account) -> None:
    """Make the knowledge library available for the consolidated acceptance run."""
    samples = [
        ("驿站代收核对指南", "support_internal", "核对运单、站点扫描、入库凭证和取件登记。"),
        ("多包裹订单查询", "buyer_public", "在订单详情逐件查看对应运单及最新物流进展。"),
        ("物流停滞跟进流程", "support_internal", "根据最近扫描时间核对承运方，并记录后续跟进。"),
    ]
    for title, audience, body in samples:
        upload = read_upload(title + ".md", BytesIO(f"## 核对步骤\n\n{body}\n\n本资料用于本机验收。".encode()))
        result = import_document(db, admin, title, audience, upload)
        if result.document.active_version is None:
            publish_version(db, admin, result.document.id, result.version.version, None)


def main() -> None:
    """Initialize the isolated database and serve the built application."""
    # Keep example documents out of any shared external vector index.
    os.environ.pop("KNOWLEDGE_MILVUS_URL", None)
    app = create_app(DB)

    @app.middleware("http")
    async def staff_entry(request: Request, call_next):
        """Open staff sign-in directly from the dedicated server root."""
        if request.method == "GET" and request.url.path == "/":
            return RedirectResponse("/manage/login")
        return await call_next(request)

    with TestClient(app):
        with app.state.sessions() as db:
            support, admin = accounts(db)
            seed_queue(db, support)
            if db.scalar(select(KnowledgeDocument.id).limit(1)) is None:
                seed_knowledge(db, admin)
    uvicorn.run(app, host="127.0.0.3", port=PORT)


if __name__ == "__main__":
    main()
