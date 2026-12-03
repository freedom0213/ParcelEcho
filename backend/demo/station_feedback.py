"""向指定工单写入一条仅客服可见的模拟驿站反馈。"""

import argparse

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.tickets.service import record_station_report
from demo.tracking import DATABASE


def main() -> None:
    """本地脚本只使用已有演示数据库。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ticket", type=int, required=True)
    parser.add_argument("--result", choices=["found", "missing"], required=True)
    args = parser.parse_args()
    if not DATABASE.is_file():
        parser.exit(1, "请先启动本机服务。\n")
    engine = create_engine(f"sqlite:///{DATABASE}")
    try:
        with Session(engine) as db:
            record_station_report(db, args.ticket, args.result)
    except HTTPException as error:
        parser.exit(1, f"{error.detail}\n")
    finally:
        engine.dispose()
    print(f"工单 #{args.ticket} 的模拟驿站反馈已就绪。")


if __name__ == "__main__":
    main()
