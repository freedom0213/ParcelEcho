"""Milvus stores derived vectors for immutable SQLite knowledge chunks."""

import hashlib
import logging
import math
import os
import re
from collections.abc import Sequence
from dataclasses import dataclass

import httpx

logger = logging.getLogger(__name__)
BATCH_SIZE = 16


class VectorUnavailable(RuntimeError):
    """The configured vector service cannot complete a request."""


@dataclass(frozen=True)
class VectorSettings:
    milvus_url: str
    embed_url: str
    model: str
    collection: str
    dimension: int
    min_similarity: float
    token: str

    @classmethod
    def from_env(cls) -> "VectorSettings | None":
        milvus_url = os.getenv("KNOWLEDGE_MILVUS_URL", "").strip()
        if not milvus_url:
            return None
        try:
            dimension = int(os.getenv("KNOWLEDGE_EMBED_DIMENSION", "1024"))
            similarity = float(os.getenv("KNOWLEDGE_VECTOR_MIN_SIMILARITY", "0.5"))
            prefix = os.getenv("KNOWLEDGE_MILVUS_COLLECTION", "parcel_knowledge")
            model = os.getenv("KNOWLEDGE_EMBED_MODEL", "bge-m3").strip()
            if not 2 <= dimension <= 32768 or not -1 <= similarity <= 1 or not model:
                raise ValueError
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,220}", prefix):
                raise ValueError
            embed_url = os.getenv("KNOWLEDGE_OLLAMA_URL", "http://127.0.0.1:11434").strip()
            if any(httpx.URL(url).scheme not in {"http", "https"} or not httpx.URL(url).host
                   for url in (milvus_url, embed_url)):
                raise ValueError
        except (ValueError, httpx.InvalidURL):
            raise VectorUnavailable("向量检索配置无效") from None
        model_key = hashlib.sha256(f"{model}:{dimension}".encode()).hexdigest()[:12]
        return cls(milvus_url.rstrip("/"), embed_url.rstrip("/"), model, f"{prefix}_{model_key}",
                   dimension, similarity, os.getenv("KNOWLEDGE_MILVUS_TOKEN", ""))


class VectorIndex:
    def __init__(self, settings: VectorSettings):
        self.settings = settings

    def _post(self, client: httpx.Client, url: str, payload: dict, *, service: str, **kwargs) -> dict:
        try:
            response = client.post(url, json=payload, **kwargs)
            response.raise_for_status()
            result = response.json()
            if not isinstance(result, dict):
                raise ValueError
            return result
        except (httpx.HTTPError, ValueError) as error:
            logger.warning("knowledge_vector_request_failed service=%s type=%s", service, type(error).__name__)
            raise VectorUnavailable(f"{service} 请求失败") from None

    def _embed(self, client: httpx.Client, texts: list[str]) -> list[list[float]]:
        s = self.settings
        result = self._post(client, s.embed_url + "/api/embed", {
            "model": s.model, "input": texts, "truncate": False,
        }, service="Ollama").get("embeddings")
        if not isinstance(result, list) or len(result) != len(texts) or any(
            not isinstance(vector, list) or len(vector) != s.dimension
            or not all(type(value) in (int, float) and math.isfinite(value) for value in vector)
            or not any(vector)
            for vector in result
        ):
            raise VectorUnavailable("向量模型返回的数量或维度不正确")
        return result

    def _milvus(self, client: httpx.Client, action: str, **payload):
        s = self.settings
        headers = {"Authorization": f"Bearer {s.token}"} if s.token else {}
        result = self._post(client, s.milvus_url + "/v2/vectordb/" + action, {
            "collectionName": s.collection, **payload,
        }, service="Milvus", headers=headers)
        if result.get("code") != 0:
            logger.warning("knowledge_milvus_failed action=%s code=%s", action, result.get("code"))
            raise VectorUnavailable("Milvus 请求失败")
        return result.get("data")

    def _ensure_collection(self, client: httpx.Client) -> None:
        def exists() -> bool:
            data = self._milvus(client, "collections/has")
            if not isinstance(data, dict) or not isinstance(data.get("has"), bool):
                raise VectorUnavailable("Milvus 返回的集合状态无效")
            return data["has"]

        if exists():
            return
        try:
            self._milvus(client, "collections/create",
                         schema={"autoID": False, "enableDynamicField": False, "fields": [
                             {"fieldName": "id", "dataType": "Int64", "isPrimary": True},
                             {"fieldName": "version_id", "dataType": "Int64"},
                             {"fieldName": "vector", "dataType": "FloatVector",
                              "elementTypeParams": {"dim": str(self.settings.dimension)}},
                         ]},
                         indexParams=[{"fieldName": "vector", "indexName": "vector_index",
                                       "indexType": "AUTOINDEX", "metricType": "COSINE"}],
                         params={"consistencyLevel": "Strong"})
        except VectorUnavailable:
            if not exists():  # 另一条发布请求可能已经建好集合。
                raise

    def index_version(self, version_id: int, chunks: Sequence[tuple[int, str]]) -> None:
        with httpx.Client(timeout=httpx.Timeout(90.0, connect=3.0), trust_env=False) as client:
            self._ensure_collection(client)
            for offset in range(0, len(chunks), BATCH_SIZE):
                batch = chunks[offset:offset + BATCH_SIZE]
                embeddings = self._embed(client, [text for _, text in batch])
                result = self._milvus(client, "entities/upsert", data=[
                    {"id": chunk_id, "version_id": version_id, "vector": vector}
                    for (chunk_id, _), vector in zip(batch, embeddings, strict=True)
                ])
                if not isinstance(result, dict) or result.get("upsertCount") != len(batch):
                    raise VectorUnavailable("Milvus 未确认写入全部片段")

    def search(self, query: str, version_ids: list[int], limit: int) -> list[int]:
        if not version_ids:
            return []
        with httpx.Client(timeout=httpx.Timeout(10.0, connect=2.0), trust_env=False) as client:
            vector, = self._embed(client, [query])
            hits = self._milvus(client, "entities/search",
                                annsField="vector", data=[vector], limit=limit,
                                filter=f"version_id in {version_ids}", consistencyLevel="Strong")
        try:
            return [int(hit["id"]) for hit in hits if float(hit["distance"]) >= self.settings.min_similarity]
        except (TypeError, KeyError, ValueError, OverflowError):
            raise VectorUnavailable("Milvus 返回的查询结果无效") from None


def configured_index() -> VectorIndex | None:
    settings = VectorSettings.from_env()
    return VectorIndex(settings) if settings else None
