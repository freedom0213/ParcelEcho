from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class LoginInput(BaseModel):
    """登录凭证；身份与角色只能来自服务端。"""

    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=256)
    expected_role: Literal["buyer", "support"] | None = None


class AccountInfo(BaseModel):
    """供 Vue 展示和路由跳转使用的公开身份信息。"""

    model_config = ConfigDict(from_attributes=True)
    username: str
    display_name: str
    role: Literal["buyer", "support"]


class SessionInfo(AccountInfo):
    can_manage_configuration: bool
