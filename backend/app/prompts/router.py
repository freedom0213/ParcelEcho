from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app.auth.dependencies import Database, SupportAccount, admin_account
from . import service
from .preview import render_preview
from .schemas import ActivationRequest, DraftRequest, DraftResult, PreviewRequest, PreviewResult, TemplateView, VersionView

router = APIRouter(prefix="/api/support/prompts", tags=["Prompt 配置"], dependencies=[Depends(admin_account)])
Offset = Annotated[int, Query(ge=0)]
Limit = Annotated[int, Query(ge=1, le=100)]


@router.get("", response_model=list[TemplateView])
def templates(user: SupportAccount, db: Database):
    """查看可配置场景及当前生效版本。"""
    return service.list_templates(db)


@router.get("/{key}/versions", response_model=list[VersionView])
def versions(key: str, user: SupportAccount, db: Database, offset: Offset = 0, limit: Limit = 20):
    """分页面查看 Prompt 内容与版本记录。"""
    return service.list_versions(db, key, offset, limit)


@router.post("/{key}/versions", response_model=DraftResult, status_code=201,
             responses={200: {"model": DraftResult, "description": "内容相同，复用已有版本"}})
def save_draft(key: str, data: DraftRequest, user: SupportAccount, db: Database, response: Response):
    """保存不可变版本，等管理者试跑和发布。"""
    result = service.create_draft(db, user, key, data.content)
    if result.reused:
        response.status_code = 200
    return result


@router.post("/{key}/preview", response_model=PreviewResult)
def preview(key: str, data: PreviewRequest, user: SupportAccount, db: Database):
    """用指定版本和调用方提供的样例生成一次预览。"""
    item = service.get_version(db, key, data.version)
    return render_preview(key, item.content, data)


@router.post("/{key}/activate", response_model=TemplateView)
def activate(key: str, data: ActivationRequest, user: SupportAccount, db: Database):
    """发布草稿或重新启用历史版本。"""
    return service.activate_version(db, user, key, data)
