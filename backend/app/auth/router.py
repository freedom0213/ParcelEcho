from fastapi import APIRouter, Request, Response

from . import service
from .dependencies import CurrentAccount, Database, can_manage_configuration
from .schemas import AccountInfo, LoginInput, SessionInfo

router = APIRouter(prefix="/api/auth", tags=["身份"])


@router.post("/login", response_model=AccountInfo)
def login(data: LoginInput, request: Request, response: Response, db: Database):
    """统一登录入口，通过 HttpOnly Cookie 维持本机会话。"""
    user, token = service.login(
        db, data.username, data.password, request.cookies.get(service.COOKIE_NAME),
        expected_role=data.expected_role,
    )
    response.set_cookie(service.COOKIE_NAME, token, max_age=service.SESSION_SECONDS,
                        httponly=True, samesite="strict", path="/")
    return user


@router.get("/me", response_model=SessionInfo)
def me(user: CurrentAccount):
    """刷新页面时恢复账号身份。"""
    return SessionInfo(**AccountInfo.model_validate(user).model_dump(),
                       can_manage_configuration=can_manage_configuration(user))


@router.post("/logout", status_code=204)
def logout(request: Request, db: Database) -> Response:
    """撤销会话并清除浏览器中的凭证。"""
    service.logout(db, request.cookies.get(service.COOKIE_NAME))
    response = Response(status_code=204)
    response.delete_cookie(service.COOKIE_NAME, path="/")
    return response
