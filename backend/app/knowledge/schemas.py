from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Audience = Literal["buyer_public", "support_internal"]
SearchStrategy = Literal["fts5", "substring", "vector", "hybrid"]
VectorStatus = Literal["ready", "disabled", "unavailable", "skipped"]
VersionNumber = Annotated[int, Field(ge=1)]


class DocumentView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    audience: Audience
    active_version: int | None
    created_by: int
    created_at: str
    archived_at: str | None
    archived_by: int | None


class VersionView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    version: int
    filename: str
    source_format: Literal["md", "txt"]
    content_sha256: str
    chunk_count: int
    chunk_max_chars: int
    chunk_overlap_chars: int
    created_by: int
    created_at: str
    published_at: str | None
    published_by: int | None


class ImportResult(BaseModel):
    document: DocumentView
    version: VersionView
    reused: bool


class ChunkView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    position: int
    section_path: list[str]
    text: str


class ChunkPage(BaseModel):
    document_id: int
    version: int
    total: int
    items: list[ChunkView]


class PublishVersion(BaseModel):
    """首次发布传 null，替换版本时传管理者看到的生效版本号。"""

    expected_active_version: VersionNumber | None


class SearchRequest(BaseModel):
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=160)]
    audience: Audience = Field(default="support_internal", description="buyer_public 模拟买家范围，support_internal 查询全部客服可见资料")
    limit: int = Field(default=5, ge=1, le=20)
    mode: Literal["keyword", "vector", "hybrid"] = "hybrid"


class KnowledgeSource(BaseModel):
    document_id: int
    title: str
    audience: Audience
    version: int
    chunk_id: int
    position: int
    section_path: list[str]


class SearchHit(KnowledgeSource):
    snippet: str


class SearchResult(BaseModel):
    query: str
    audience: Audience
    strategy: SearchStrategy
    vector_status: VectorStatus
    items: list[SearchHit]
