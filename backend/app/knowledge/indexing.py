"""Build or backfill Milvus vectors from the SQLite knowledge source."""

import argparse
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from .models import KnowledgeChunk, KnowledgeDocument, KnowledgeVersion
from .vectors import VectorIndex, VectorUnavailable, configured_index


def version_texts(db: Session, version_id: int, title: str) -> list[tuple[int, str]]:
    rows = db.execute(select(KnowledgeChunk.id, KnowledgeChunk.section_path, KnowledgeChunk.text)
                      .where(KnowledgeChunk.version_id == version_id).order_by(KnowledgeChunk.position))
    return [(chunk_id, "\n".join([title, *section, body])) for chunk_id, section, body in rows]


def backfill(db: Session, vectors: VectorIndex) -> int:
    versions = db.execute(select(KnowledgeVersion.id, KnowledgeDocument.title)
                          .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeVersion.document_id)
                          .where(KnowledgeDocument.archived_at.is_(None),
                                 KnowledgeDocument.active_version == KnowledgeVersion.version)
                          .order_by(KnowledgeVersion.id)).all()
    total = 0
    for version_id, title in versions:
        chunks = version_texts(db, version_id, title)
        db.rollback()
        vectors.index_version(version_id, chunks)
        total += len(chunks)
    return total


def main() -> None:
    parser = argparse.ArgumentParser(description="为当前已发布的知识片段补建 Milvus 索引")
    parser.add_argument("--db", type=Path, default=Path(__file__).resolve().parents[2] / "data" / "parcel.db")
    args = parser.parse_args()
    if not args.db.is_file():
        parser.exit(1, "请先启动后端创建或迁移 SQLite 数据库。\n")
    engine = create_engine(f"sqlite:///{args.db.resolve()}")
    try:
        vectors = configured_index()
        if vectors is None:
            raise VectorUnavailable("请设置 KNOWLEDGE_MILVUS_URL")
        with Session(engine) as db:
            print(f"已写入 {backfill(db, vectors)} 个已发布片段的向量。")
    except VectorUnavailable as error:
        parser.exit(1, f"补建索引失败：{error}\n")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
