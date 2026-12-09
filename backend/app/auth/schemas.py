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
    role: Literal["buyer", "support", "admin"]
    must_change_password: bool


class SessionInfo(AccountInfo):
    """公开当前会话的管理能力。"""

    can_manage_configuration: bool


class PasswordChange(BaseModel):
    """本人修改后台密码时提交的原凭证和新凭证。"""

    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=12, max_length=256)
