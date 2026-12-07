"""固定物流场景及其本地命令行入口。所有时间使用北京时间。"""
import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import create_engine, delete, func, select, text
from sqlalchemy.orm import Session

from app.auth.models import Account  # noqa: F401 注册订单外键依赖的表
from app.logistics.models import TrackingEvent
from app.logistics.scenarios import DOOR_DELIVERIES, ROUTES, TRANSFER_TIMES, shipment_stage
from app.orders.models import Order


# 小地图采用 400 × 260 本地坐标，节点代表最后一次扫描位置。
STEPS = (
    (0, "已揽收", "西岸揽收点", "快递扫描", "包裹已交给承运方。", 52, 194),
    (90, "运输中", "城南分拨中心", "分拨扫描", "包裹已完成分拣，等待发往配送站。", 151, 155),
    (990, "派送中", "东桥配送站", "配送扫描", "包裹已到达末端配送站，开始派送。", 258, 101),
    (1312, "驿站代收", "星河驿站", "快递签收记录", "快递记录为驿站代收，仍需核对实际取件情况。", 343, 58),
    (1530, "已签收", "星河驿站", "驿站取件记录", "该运单已有一条演示取件记录。", 343, 58),
)

INITIAL_COUNTS = {"PE-1001": 2, "PE-1002": 4, "PE-1003": 2, "PE-1004": 5, "PE-1005": 2, "PE-2001": 5}
DATABASE = Path(__file__).resolve().parents[1] / "data" / "parcel.db"


def append_step(db: Session, order: Order, step: int) -> None:
    """写入一个场景节点，同时更新订单列表使用的状态快照。"""
    minutes, status, location, source, description, x, y = STEPS[step - 1]
    route = ROUTES.get(order.number, ())
    location = next((name for sequence, name, _ in route if sequence == min(step, 4)), location)
    if order.number in DOOR_DELIVERIES and step == 5:
        source, description = "上门签收记录", "包裹已直接送达并完成签收。"
    if step == 3:
        fill_transfers(db, order)
    write_event(db, order, step, minutes, status, location, source, description, x, y)
    order.status = shipment_stage(status)


def write_event(db, order, sequence, minutes, status, location, source, description, x=None, y=None):
    start = datetime.fromisoformat(order.ordered_on).replace(
        hour=16, minute=40, tzinfo=timezone(timedelta(hours=8))
    )
    db.add(TrackingEvent(order_number=order.number, sequence=sequence,
                         occurred_at=(start + timedelta(minutes=minutes)).isoformat(timespec="minutes"),
                         status=status, location=location, source=source,
                         description=description, map_x=x, map_y=y))


def fill_transfers(db: Session, order: Order, *, first_only: bool = False) -> None:
    for sequence, location, _ in ROUTES.get(order.number, ()):
        if sequence not in TRANSFER_TIMES or (first_only and sequence != 21):
            continue
        if db.get(TrackingEvent, (order.number, sequence)) is None:
            exceptional = order.number == "PE-1005" and sequence == 21
            write_event(db, order, sequence, TRANSFER_TIMES[sequence],
                        "运输异常" if exceptional else "运输中", location, "转运扫描",
                        "转运延误，后续线路等待恢复。" if exceptional else "包裹到达转运中心，等待下一段运输。")


def seed_tracking(db: Session) -> None:
    """首次启动或从第一阶段升级时补齐轨迹；已有进度继续保留。"""
    for number, count in INITIAL_COUNTS.items():
        order = db.get(Order, number)
        if db.get(TrackingEvent, (number, 1)) is None:
            seed_order(db, order, count)
        if db.get(TrackingEvent, (number, 3)) is not None:
            fill_transfers(db, order)
        elif number == "PE-1003":
            fill_transfers(db, order, first_only=True)
        order.status = shipment_stage(order.status)


def seed_order(db: Session, order: Order, count: int) -> None:
    for step in range(1, count + 1):
        if step != 4 or order.number not in DOOR_DELIVERIES:
            append_step(db, order, step)
    if order.number in {"PE-1003", "PE-1005"} and count == 2:
        fill_transfers(db, order, first_only=True)
        if order.number == "PE-1005":
            order.status = "运输异常"


def apply_demo(db: Session, number: str, action: str) -> str:
    """在 SQLite 写锁内推进或重置一笔样例，避免并发写入同一序号。"""
    db.execute(text("BEGIN IMMEDIATE"))
    order = db.get(Order, number)
    if order is None or number not in INITIAL_COUNTS:
        raise ValueError("请先启动服务以加载演示订单")
    if action == "reset":
        db.execute(delete(TrackingEvent).where(TrackingEvent.order_number == number))
        seed_order(db, order, INITIAL_COUNTS[number])
    elif action == "advance":
        last = db.scalar(select(func.max(TrackingEvent.sequence)).where(
            TrackingEvent.order_number == number, TrackingEvent.sequence <= len(STEPS)
        )) or 0
        if last == len(STEPS):
            return f"{number} 已到最终节点，无新增事件"
        append_step(db, order, 5 if last == 3 and number in DOOR_DELIVERIES else last + 1)
    else:
        raise ValueError("未知操作")
    return f"{number} · {order.status}"


def main() -> None:
    """命令行只操作已启动过的本地演示库。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["advance", "reset"])
    parser.add_argument("--order", choices=list(INITIAL_COUNTS), default="PE-1001")
    args = parser.parse_args()
    if not DATABASE.is_file():
        parser.exit(1, "请先启动服务初始化数据库\n")
    with Session(create_engine(f"sqlite:///{DATABASE}")) as db, db.begin():
        result = apply_demo(db, args.order, args.action)
    print(result)


if __name__ == "__main__":
    main()
