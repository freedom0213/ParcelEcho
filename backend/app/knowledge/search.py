import json
import re
from dataclasses import dataclass
from typing import Literal

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from .schemas import KnowledgeSource, SearchHit, SearchRequest, SearchResult

WORD = re.compile(r"[^\W_]+")
SNIPPET_CHARS = 160


@dataclass(frozen=True)
class RetrievedChunk:
    source: KnowledgeSource
    body: str
    snippet: str

# 查询时再核对生效版本和可见范围，避免使用过期的索引条目。
ACTIVE_CHUNKS = """
    FROM kb_chunks_fts
    JOIN kb_chunks AS chunk ON chunk.id = kb_chunks_fts.rowid
    JOIN kb_document_versions AS version ON version.id = chunk.version_id
    JOIN kb_documents AS document ON document.id = version.document_id
    WHERE document.archived_at IS NULL AND document.active_version = version.version
      AND (:include_internal OR document.audience = 'buyer_public')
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


def _excerpt(body: str, terms: list[str]) -> str:
    if len(body) <= SNIPPET_CHARS:
        return body
    lowered = body.lower()
    positions = (lowered.find(term) for term in terms)
    match = min((offset for offset in positions if offset >= 0), default=0)
    start = max(0, min(match - 32, len(body) - SNIPPET_CHARS))
    end = start + SNIPPET_CHARS
    return ("…" if start else "") + body[start:end] + ("…" if end < len(body) else "")


def retrieve_chunks(db: Session, data: SearchRequest) -> tuple[Literal["fts5", "substring"], list[RetrievedChunk]]:
    words = list(dict.fromkeys(word.lower() for word in WORD.findall(data.query) if len(word) >= 2))
    if not words:
        raise HTTPException(422, "请输入至少两个连续的文字或数字")

    # 从输入提取字词后生成 FTS 表达式，避免将搜索框原文解释为 FTS 运算符。
    grams = list(dict.fromkeys(word[index:index + 3] for word in words for index in range(len(word) - 2)))
    short_terms = [word for word in words if len(word) == 2]
    parameters = {"include_internal": data.audience == "support_internal", "limit": data.limit}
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

    return strategy, [
        RetrievedChunk(
            source=KnowledgeSource(
                document_id=row["document_id"], title=row["title"], audience=row["audience"], version=row["version"],
                chunk_id=row["chunk_id"], position=row["position"], section_path=json.loads(row["section_path"]),
            ),
            body=row["body"], snippet=_excerpt(row["body"], words + grams),
        )
        for row in rows
    ]


def search_chunks(db: Session, data: SearchRequest) -> SearchResult:
    strategy, chunks = retrieve_chunks(db, data)
    return SearchResult(query=data.query, audience=data.audience, strategy=strategy, items=[
        SearchHit(**chunk.source.model_dump(), snippet=chunk.snippet) for chunk in chunks
    ])
