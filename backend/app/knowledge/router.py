from typing import Annotated

from fastapi import APIRouter, Form, Path, Query, Response, UploadFile

from app.auth.dependencies import ConfigurationManager as Manager
from app.auth.dependencies import Database, SupportAccount as Staff
from . import service
from .schemas import Audience, ChunkPage, DocumentView, ImportResult, PublishVersion, SearchRequest, SearchResult, VersionView
from .search import search_chunks

router = APIRouter(prefix="/api/support/knowledge", tags=["知识库"])


Identifier = Annotated[int, Path(ge=1)]
Offset = Annotated[int, Query(ge=0)]
Limit = Annotated[int, Query(ge=1, le=100)]


@router.post("/search", response_model=SearchResult)
def search(data: SearchRequest, user: Staff, db: Database):
    """调试当前已发布知识的检索，可模拟买家可见范围。"""
    return search_chunks(db, data)


@router.get("/documents", response_model=list[DocumentView])
def documents(user: Staff, db: Database, offset: Offset = 0, limit: Limit = 20):
    """列出文档，包括未发布和已下架文档。"""
    return service.list_documents(db, offset, limit)


@router.post("/documents", response_model=ImportResult, status_code=201,
             responses={200: {"model": ImportResult, "description": "已存在相同内容，复用已有版本"}})
def import_document(file: UploadFile, title: Annotated[str, Form(min_length=1, max_length=160)],
                    user: Manager, db: Database, response: Response,
                    audience: Annotated[Audience, Form()] = "support_internal"):
    """导入 UTF-8 Markdown 或 TXT 并生成草稿版本。"""
    upload = service.read_upload(file.filename, file.file)
    result = service.import_document(db, user, title, audience, upload)
    if result.reused:
        response.status_code = 200
    return result


@router.get("/documents/{document_id}", response_model=DocumentView)
def document(document_id: Identifier, user: Staff, db: Database):
    return service.get_document(db, document_id)


@router.get("/documents/{document_id}/versions", response_model=list[VersionView])
def versions(document_id: Identifier, user: Staff, db: Database, offset: Offset = 0, limit: Limit = 20):
    return service.list_versions(db, document_id, offset, limit)


@router.post("/documents/{document_id}/versions", response_model=ImportResult, status_code=201,
             responses={200: {"model": ImportResult, "description": "已存在相同内容，复用已有版本"}})
def import_version(document_id: Identifier, file: UploadFile, user: Manager, db: Database, response: Response):
    """导入新草稿，保留当前生效版本。"""
    upload = service.read_upload(file.filename, file.file)
    result = service.import_version(db, user, document_id, upload)
    if result.reused:
        response.status_code = 200
    return result


@router.get("/documents/{document_id}/versions/{version}/chunks", response_model=ChunkPage)
def chunks(document_id: Identifier, version: Identifier, user: Staff, db: Database,
           offset: Offset = 0, limit: Limit = 20):
    """按正文顺序预览指定版本的片段及章节路径。"""
    return service.preview_chunks(db, document_id, version, offset, limit)


@router.post("/documents/{document_id}/versions/{version}/publish", response_model=DocumentView)
def publish(document_id: Identifier, version: Identifier, data: PublishVersion, user: Manager, db: Database):
    """核对当前生效版本号后，切换本次发布的版本。"""
    return service.publish_version(db, user, document_id, version, data.expected_active_version)


@router.post("/documents/{document_id}/archive", response_model=DocumentView)
def archive(document_id: Identifier, user: Manager, db: Database):
    """下架文档并保留版本及片段供追溯。"""
    return service.archive_document(db, user, document_id)
