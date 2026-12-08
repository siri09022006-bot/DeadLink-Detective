"""Tiny schema upgrader for existing SQLite databases.

`Base.metadata.create_all()` creates missing tables but never adds columns to tables that already
exist. Users who ran the MVP therefore have a `deadlink.db` without the new crawl / redirect columns.
`upgrade_schema()` adds any missing column with `ALTER TABLE ... ADD COLUMN`; it is safe to run on
every start-up and never deletes or rewrites existing data. Old rows get the defaults below
(e.g. an old scan counts as "1 page scanned").
"""
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

# table -> {column: SQL type and default}
NEW_COLUMNS: dict[str, dict[str, str]] = {
    "scans": {
        "crawl_depth": "INTEGER NOT NULL DEFAULT 0",
        "max_pages": "INTEGER NOT NULL DEFAULT 1",
        "pages_discovered": "INTEGER NOT NULL DEFAULT 1",
        "pages_scanned": "INTEGER NOT NULL DEFAULT 1",
        "images_checked": "INTEGER NOT NULL DEFAULT 0",
        "broken_images": "INTEGER NOT NULL DEFAULT 0",
        "anchors_checked": "INTEGER NOT NULL DEFAULT 0",
        "broken_anchors": "INTEGER NOT NULL DEFAULT 0",
    },
    "link_results": {
        "resource_type": "VARCHAR(10) NOT NULL DEFAULT 'Link'",
        "source_page": "VARCHAR(4096)",
        "redirect_chain": "JSON",
        "redirect_loop": "BOOLEAN NOT NULL DEFAULT 0",
    },
}


def upgrade_schema(engine: Engine) -> list[str]:
    """Add missing columns. Returns the list of 'table.column' names that were added."""
    added: list[str] = []
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    with engine.begin() as connection:
        for table, columns in NEW_COLUMNS.items():
            if table not in existing_tables:
                continue  # create_all() has just created it with every column
            present = {column["name"] for column in inspector.get_columns(table)}
            for name, definition in columns.items():
                if name not in present:
                    connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {definition}"))
                    added.append(f"{table}.{name}")
    return added
