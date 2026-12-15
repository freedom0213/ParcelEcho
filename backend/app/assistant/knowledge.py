# 把知识库检索接到 AI 客服，记录检索状态和来源，并整理供模型使用的片段。

import logging
from time import perf_counter

from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from app.knowledge.schemas import Audience, SearchRequest
from app.knowledge.search import RetrievedChunk, retrieve_chunks
from .trace import RunTrace

logger = logging.getLogger(__name__)


# 按买家或客服的资料范围检索最多三个片段，并记录耗时、状态和来源。
def lookup_knowledge(sessions: sessionmaker, trace: RunTrace, query: str, *,
                     audience: Audience, agent: str, tool: str) -> list[RetrievedChunk]:
    started = perf_counter()
    chunks = []
    status = "no_match"
    query = query.strip()[:160].strip()
    if len(query) >= 2:
        try:
            with sessions() as db:
                _, vector_status, chunks = retrieve_chunks(db, SearchRequest(query=query, audience=audience, limit=3))
            if chunks:
                status = "matched"
            elif vector_status == "unavailable":
                status = "unavailable"
        except HTTPException as error:
            if error.status_code != 422:
                raise
        except SQLAlchemyError:
            status = "unavailable"
            logger.warning("assistant_knowledge_unavailable run=%s", trace.number)
    trace.record_knowledge(agent, tool, round((perf_counter() - started) * 1000), status,
                           [chunk.source for chunk in chunks])
    return chunks


# 将命中片段转换为包含正文和来源的模型输入。
def knowledge_payload(chunks: list[RetrievedChunk]) -> list[dict]:
    return [{"来源": chunk.source.model_dump(), "内容": chunk.body} for chunk in chunks]
