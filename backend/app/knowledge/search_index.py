from sqlalchemy.engine import Connection

SEARCH_REVISION = "0002_knowledge_search"

INDEX_ACTIVE_CHUNKS = """
    INSERT INTO kb_chunks_fts(rowid, title, section, body)
    SELECT chunk.id, document.title,
           COALESCE((SELECT group_concat(value, ' / ') FROM json_each(chunk.section_path)), ''),
           chunk.text
    FROM kb_documents AS document
    JOIN kb_document_versions AS version
      ON version.document_id = document.id AND version.version = document.active_version
    JOIN kb_chunks AS chunk ON chunk.version_id = version.id
    WHERE document.archived_at IS NULL
"""


def create_search_index(connection: Connection) -> None:
    """为已有发布版本补建索引，在后续发布、下架事务内同步该文档的索引。"""
    connection.exec_driver_sql("""
        CREATE VIRTUAL TABLE kb_chunks_fts USING fts5(title, section, body, tokenize='trigram')
    """)
    connection.exec_driver_sql(INDEX_ACTIVE_CHUNKS)
    connection.exec_driver_sql(f"""
        CREATE TRIGGER kb_sync_document_search
        AFTER UPDATE OF active_version, archived_at, title ON kb_documents
        WHEN old.active_version IS NOT new.active_version
          OR old.archived_at IS NOT new.archived_at
          OR old.title IS NOT new.title
        BEGIN
            DELETE FROM kb_chunks_fts
            WHERE rowid IN (
                SELECT chunk.id
                FROM kb_document_versions AS version
                JOIN kb_chunks AS chunk ON chunk.version_id = version.id
                WHERE version.document_id = old.id AND version.version = old.active_version
            );
            {INDEX_ACTIVE_CHUNKS} AND document.id = new.id;
        END
    """)
