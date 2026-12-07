import json
import logging
import re
from dataclasses import dataclass
from typing import Literal

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from .schemas import KnowledgeSource, SearchHit, SearchRequest, SearchResult, SearchStrategy, VectorStatus
from .vectors import VectorUnavailable, configured_index

WORD = re.compile(r"[^\W_]+")
SNIPPET_CHARS = 160
RRF_K = 60
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RetrievedChunk:
    source: KnowledgeSource
    body: str
    snippet: str

ACTIVE_VERSIONS = """
    JOIN kb_documents AS document ON document.id = version.document_id
    WHERE document.archived_at IS NULL AND document.active_version = version.version
      AND (:include_internal OR document.audience = 'buyer_public')
"""
CHUNK_VERSIONS = "JOIN kb_document_versions AS version ON version.id = chunk.version_id"
ACTIVE_CHUNKS = f"""
    FROM kb_chunks_fts
    JOIN kb_chunks AS chunk ON chunk.id = kb_chunks_fts.rowid
    {CHUNK_VERSIONS}
    {ACTIVE_VERSIONS}
"""
RESULT_FIELDS = """
    document.id AS document_id, document.title, document.audience, version.version,
    chunk.id AS chunk_id, chunk.position, chunk.section_path, chunk.text AS body
"""
FULL_TEXT = text(f"""
    SELECT {RESULT_FIELDS}
    {ACTIVE_CHUNKS} AND kb_chunks_fts MATCH :expression
    ORDER BY bm25(kb_chunks_fts, 4.0, 2.0, 1.0), document.id, chunk.position
    LIMIT :limit
""")
SHORT_TEXT = text(f"""
    SELECT {RESULT_FIELDS}
    {ACTIVE_CHUNKS}
      AND EXISTS (
          SELECT 1 FROM json_each(:terms) AS term
          WHERE instr(lower(kb_chunks_fts.title), term.value)
             OR instr(lower(kb_chunks_fts.section), term.value)
             OR instr(lower(kb_chunks_fts.body), term.value)
      )
    ORDER BY EXISTS (
        SELECT 1 FROM json_each(:terms) AS term WHERE instr(lower(kb_chunks_fts.title), term.value)
    ) DESC, document.id, chunk.position
    LIMIT :limit
""")
VISIBLE_VERSIONS = text(f"SELECT version.id FROM kb_document_versions AS version {ACTIVE_VERSIONS}")
VISIBLE_VECTOR_CHUNKS = text(f"""
    SELECT {RESULT_FIELDS}
    FROM kb_chunks AS chunk
    {CHUNK_VERSIONS}
    {ACTIVE_VERSIONS} AND chunk.id IN (SELECT value FROM json_each(:ids))
""")


def _excerpt(body: str, terms: list[str]) -> str:
    if len(body) <= SNIPPET_CHARS:
        return body
    lowered = body.lower()
    positions = (lowered.find(term) for term in terms)
    match = min((offset for offset in positions if offset >= 0), default=0)
    start = max(0, min(match - 32, len(body) - SNIPPET_CHARS))
    end = start + SNIPPET_CHARS
    return ("…" if start else "") + body[start:end] + ("…" if end < len(body) else "")


def _keyword_rows(db: Session, words: list[str], grams: list[str], include_internal: bool,
                  limit: int) -> tuple[Literal["fts5", "substring"], list]:
    # 从输入提取字词后生成 FTS 表达式，避免将搜索框原文解释为 FTS 运算符。
    short_terms = [word for word in words if len(word) == 2]
    parameters = {"include_internal": include_internal, "limit": limit}
    strategy: Literal["fts5", "substring"] = "fts5"
    rows = []
    if grams:
        # 完整短语也参与 BM25，给完整命中额外权重，同时保留自然问句的局部召回。
        phrases = [word for word in words if len(word) > 3]
        expression = " OR ".join(f'"{term}"' for term in phrases + grams)
        rows = db.execute(FULL_TEXT, {**parameters, "expression": expression}).mappings().all()
    if not rows and short_terms:
        strategy = "substring"
        rows = db.execute(SHORT_TEXT, {**parameters, "terms": json.dumps(short_terms)}).mappings().all()

    return strategy, rows


def _vector_rows(db: Session, query: str, include_internal: bool, limit: int) -> tuple[VectorStatus, list]:
    try:
        index = configured_index()
        if index is None:
            return "disabled", []
        scope = {"include_internal": include_internal}
        active_ids = list(db.scalars(VISIBLE_VERSIONS, scope))
        if not active_ids:
            return "ready", []
        ids = list(dict.fromkeys(index.search(query, active_ids, limit)))
        if not ids:
            return "ready", []
        # Milvus 只返回候选编号，SQL 再检查可见范围和当前版本，并读取可信正文。
        rows = db.execute(VISIBLE_VECTOR_CHUNKS, {**scope, "ids": json.dumps(ids)}).mappings()
        visible = {row["chunk_id"]: row for row in rows}
        return "ready", [visible[chunk_id] for chunk_id in ids if chunk_id in visible]
    except VectorUnavailable as error:
        logger.warning("knowledge_vector_search_unavailable reason=%s", error)
        return "unavailable", []


def _merge_rankings(keyword_rows: list, vector_rows: list) -> list:
    rows = {}
    scores: dict[int, float] = {}
    for ranking in (keyword_rows, vector_rows):
        for rank, row in enumerate(ranking, start=1):
            chunk_id = row["chunk_id"]
            rows[chunk_id] = row
            scores[chunk_id] = scores.get(chunk_id, 0) + 1 / (RRF_K + rank)
    return [rows[chunk_id] for chunk_id in sorted(rows, key=scores.__getitem__, reverse=True)]


def retrieve_chunks(db: Session, data: SearchRequest) -> tuple[SearchStrategy, VectorStatus, list[RetrievedChunk]]:
    words = list(dict.fromkeys(word.lower() for word in WORD.findall(data.query) if len(word) >= 2))
    if not words:
        raise HTTPException(422, "请输入至少两个连续的文字或数字")
    grams = list(dict.fromkeys(word[index:index + 3] for word in words for index in range(len(word) - 2)))
    include_internal = data.audience == "support_internal"
    limit = data.limit * 3 if data.mode == "hybrid" else data.limit
    vector_status, vector_rows = ("skipped", []) if data.mode == "keyword" else _vector_rows(
        db, data.query, include_internal, limit,
    )
    strategy: SearchStrategy
    if data.mode == "vector":
        if vector_status != "ready":
            detail = "尚未配置 Milvus 向量检索" if vector_status == "disabled" else "向量检索暂不可用"
            raise HTTPException(503, detail)
        strategy, rows = "vector", vector_rows
    else:
        strategy, rows = _keyword_rows(db, words, grams, include_internal, limit)
        if vector_status == "ready":
            strategy, rows = "hybrid", _merge_rankings(rows, vector_rows)

    return strategy, vector_status, [
        RetrievedChunk(
            source=KnowledgeSource(
                document_id=row["document_id"], title=row["title"], audience=row["audience"], version=row["version"],
                chunk_id=row["chunk_id"], position=row["position"], section_path=json.loads(row["section_path"]),
            ),
            body=row["body"], snippet=_excerpt(row["body"], words + grams),
        )
        for row in rows[:data.limit]
    ]


def search_chunks(db: Session, data: SearchRequest) -> SearchResult:
    strategy, vector_status, chunks = retrieve_chunks(db, data)
    return SearchResult(query=data.query, audience=data.audience, strategy=strategy, vector_status=vector_status, items=[
        SearchHit(**chunk.source.model_dump(), snippet=chunk.snippet) for chunk in chunks
    ])
