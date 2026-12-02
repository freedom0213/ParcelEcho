from collections.abc import Iterator

from fastapi import Request
from sqlalchemy.orm import DeclarativeBase, Session


class Base(DeclarativeBase):
    """业务表共用的 SQLAlchemy 映射基类。"""


def get_db(request: Request) -> Iterator[Session]:
    """每个请求独占一个会话，业务层决定何时提交写入。"""
    with request.app.state.sessions() as session:
        yield session
