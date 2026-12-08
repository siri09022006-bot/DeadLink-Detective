from sqlalchemy import create_engine, inspect, text

from app.database import Base
from app.migrations import NEW_COLUMNS, upgrade_schema

# The exact tables created by the original MVP (before crawling / redirect chains existed).
OLD_SCHEMA = """
CREATE TABLE scans (scan_id INTEGER PRIMARY KEY, submitted_url VARCHAR(2048) NOT NULL, scan_date DATETIME NOT NULL,
  total_links INTEGER, working_count INTEGER, redirected_count INTEGER, broken_count INTEGER,
  inaccessible_count INTEGER, unknown_count INTEGER);
CREATE TABLE link_results (result_id INTEGER PRIMARY KEY, scan_id INTEGER NOT NULL REFERENCES scans(scan_id) ON DELETE CASCADE,
  url VARCHAR(4096) NOT NULL, link_type VARCHAR(16) NOT NULL, http_status INTEGER, classification VARCHAR(20) NOT NULL,
  final_url VARCHAR(4096), error_message TEXT);
INSERT INTO scans VALUES (1, 'https://old.example/', '2026-01-01 10:00:00', 1, 0, 0, 1, 0, 0);
INSERT INTO link_results VALUES (1, 1, 'https://old.example/x', 'Internal', 404, 'Broken', 'https://old.example/x', NULL);
"""


def test_upgrade_adds_columns_keeps_old_data_and_is_idempotent(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with engine.begin() as conn:
        for statement in OLD_SCHEMA.strip().split(";\n"):
            conn.execute(text(statement))

    Base.metadata.create_all(bind=engine)  # leaves existing tables alone, exactly like app start-up
    added = upgrade_schema(engine)
    assert len(added) == sum(len(c) for c in NEW_COLUMNS.values())
    assert upgrade_schema(engine) == []  # second run changes nothing

    columns = {t: {c["name"] for c in inspect(engine).get_columns(t)} for t in NEW_COLUMNS}
    assert set(NEW_COLUMNS["scans"]) <= columns["scans"] and set(NEW_COLUMNS["link_results"]) <= columns["link_results"]

    # old rows still load through the ORM and get sensible defaults
    from sqlalchemy.orm import sessionmaker
    from app.models import Scan
    with sessionmaker(bind=engine)() as db:
        scan = db.get(Scan, 1)
        assert scan.broken_count == 1 and scan.pages_scanned == 1 and scan.crawl_depth == 0
        assert scan.results[0].resource_type == "Link" and scan.results[0].redirect_chain is None and scan.results[0].redirect_loop is False


def test_upgrade_on_fresh_database_is_a_no_op():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(bind=engine)
    assert upgrade_schema(engine) == []
