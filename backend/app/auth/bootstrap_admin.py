"""由部署人员在本机终端创建首位管理员。"""

import argparse
import getpass
import warnings

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.migrations import initialize_schema
from app.main import BACKEND
from .service import initialize_admin


def main() -> None:
    """读取隐藏输入并执行一次安全管理员初始化。"""
    parser = argparse.ArgumentParser(description="初始化 ParcelEcho 首位管理员")
    parser.add_argument("username")
    parser.add_argument("display_name")
    args = parser.parse_args()
    try:
        # 无法关闭回显时退出，避免临时密码进入终端日志。
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            password = getpass.getpass("临时密码（首次登录时修改，至少 12 字符）：")
            confirmation = getpass.getpass("再次输入临时密码：")
    except (getpass.GetPassWarning, EOFError):
        parser.exit(1, "请在支持隐藏输入的交互式终端运行。\n")
    if password != confirmation:
        parser.exit(1, "两次输入不一致。\n")

    database = BACKEND / "data" / "parcel.db"
    database.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{database}")
    try:
        initialize_schema(engine)
        with Session(engine) as db:
            created = initialize_admin(db, args.username, args.display_name, password)
    except HTTPException as error:
        parser.exit(1, f"{error.detail}\n")
    finally:
        engine.dispose()
    print("管理员已创建，请首次登录后修改临时密码。" if created else "已有管理员，账号未修改。")


if __name__ == "__main__":
    main()
