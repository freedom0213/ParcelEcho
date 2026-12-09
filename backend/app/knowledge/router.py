from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Path, Query, Response, UploadFile

from app.auth.dependencies import AdminAccount, Database, SupportAccount as Staff
from . import service
from .schemas import Audience, ChunkPage, DocumentView, ImportResult, PublishVersion, SearchRequest, SearchResult, VersionView
from .search import search_chunks

router = APIRouter(prefix="/api/support/knowledge", tags=["知识库"])


Identifier = Annotated[int, Path(ge=1)]
Offset = Annotated[int, Query(ge=0)]
Limit = Annotated[int, Query(ge=1, le=100)]


@router.post("/search", response_model=SearchResult)
def search(data: SearchRequest, user: AdminAccount, db: Database):
    """调试当前已发布知识的检索，可模拟买家可见范围。"""
    return search_chunks(db, data)


@router.get("/documents", response_model=list[DocumentView])
def documents(user: Staff, db: Database, offset: Offset = 0, limit: Limit = 20):
    """按权限列出文档，普通客服只读取已发布且未下架内容。"""
    return service.list_documents(db, offset, limit, published_only=user.role != "admin")


@router.post("/documents", response_model=ImportResult, status_code=201,
             responses={200: {"model": ImportResult, "description": "已存在相同内容，复用已有版本"}})
def import_document(file: UploadFile, title: Annotated[str, Form(min_length=1, max_length=160)],
                    user: AdminAccount, db: Database, response: Response,
                    audience: Annotated[Audience, Form()] = "support_internal"):
    """导入 UTF-8 Markdown 或 TXT 并生成草稿版本。"""
    upload = service.read_upload(file.filename, file.file)
    result = service.import_document(db, user, title, audience, upload)
    if result.reused:
        response.status_code = 200
    return result


@router.get("/documents/{document_id}", response_model=DocumentView)
def document(document_id: Identifier, user: Staff, db: Database):
    """仅向有权限的后台账号返回文档。"""
    return service.get_document(db, document_id, published_only=user.role != "admin")


@router.get("/documents/{document_id}/versions", response_model=list[VersionView])
def versions(document_id: Identifier, user: Staff, db: Database, offset: Offset = 0, limit: Limit = 20):
    """向普通客服仅返回当前生效版本，管理员可浏览完整历史。"""
    if user.role == "admin":
        return service.list_versions(db, document_id, offset, limit)
    item = service.get_document(db, document_id, published_only=True)
    return [service.get_version(db, document_id, item.active_version)] if offset == 0 else []


@router.post("/documents/{document_id}/versions", response_model=ImportResult, status_code=201,
             responses={200: {"model": ImportResult, "description": "已存在相同内容，复用已有版本"}})
def import_version(document_id: Identifier, file: UploadFile, user: AdminAccount, db: Database, response: Response):
    """导入新草稿，保留当前生效版本。"""
    upload = service.read_upload(file.filename, file.file)
    result = service.import_version(db, user, document_id, upload)
    if result.reused:
        response.status_code = 200
    return result


@router.get("/documents/{document_id}/versions/{version}/chunks", response_model=ChunkPage)
def chunks(document_id: Identifier, version: Identifier, user: Staff, db: Database,
           offset: Offset = 0, limit: Limit = 20):
    """按授权读取指定版本的片段；无法访问的版本统一返回不可见。"""
    if user.role != "admin" and service.get_document(db, document_id, published_only=True).active_version != version:
        raise HTTPException(404, "该文档版本不存在或不可见")
    return service.preview_chunks(db, document_id, version, offset, limit)


@router.post("/documents/{document_id}/versions/{version}/publish", response_model=DocumentView)
def publish(document_id: Identifier, version: Identifier, data: PublishVersion, user: AdminAccount, db: Database):
    """核对当前生效版本号后，切换本次发布的版本。"""
    return service.publish_version(db, user, document_id, version, data.expected_active_version)


@router.post("/documents/{document_id}/archive", response_model=DocumentView)
def archive(document_id: Identifier, user: AdminAccount, db: Database):
    """下架文档并保留版本及片段供追溯。"""
    return service.archive_document(db, user, document_id)
