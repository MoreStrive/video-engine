"""SQLite setup and helpers for the local-first MVP."""

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.getenv("UCOS_DATA_DIR", str(PROJECT_ROOT / "storage"))).expanduser()
DATABASE_PATH = DATA_DIR / "ucos.sqlite3"


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_database() -> None:
    with connect() as connection:
        connection.execute("PRAGMA journal_mode = WAL")
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS products (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                brief TEXT NOT NULL DEFAULT '',
                target_customer TEXT NOT NULL DEFAULT '',
                product_format TEXT NOT NULL DEFAULT 'PDF',
                status TEXT NOT NULL DEFAULT 'IDEA',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS product_versions (
                id TEXT PRIMARY KEY,
                product_id TEXT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
                version_number INTEGER NOT NULL,
                brief_snapshot TEXT NOT NULL,
                change_note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                UNIQUE(product_id, version_number)
            );

            CREATE TABLE IF NOT EXISTS product_assets (
                id TEXT PRIMARY KEY,
                product_id TEXT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
                version_id TEXT NOT NULL REFERENCES product_versions(id) ON DELETE CASCADE,
                file_name TEXT NOT NULL,
                relative_path TEXT NOT NULL UNIQUE,
                media_type TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                sha256 TEXT NOT NULL,
                qa_status TEXT NOT NULL,
                qa_report TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS approvals (
                id TEXT PRIMARY KEY,
                product_id TEXT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
                payload_json TEXT NOT NULL,
                payload_hash TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'PENDING',
                decision_note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                decided_at TEXT
            );

            CREATE TABLE IF NOT EXISTS compliance_reviews (
                id TEXT PRIMARY KEY,
                product_id TEXT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
                version_id TEXT NOT NULL REFERENCES product_versions(id) ON DELETE CASCADE,
                asset_rights_confirmed INTEGER NOT NULL DEFAULT 0,
                platform_policy_reviewed INTEGER NOT NULL DEFAULT 0,
                claims_checked INTEGER NOT NULL DEFAULT 0,
                review_notes TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'PENDING',
                reviewed_at TEXT NOT NULL,
                UNIQUE(product_id, version_id)
            );

            CREATE TABLE IF NOT EXISTS listings (
                id TEXT PRIMARY KEY,
                product_id TEXT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
                version_id TEXT NOT NULL REFERENCES product_versions(id) ON DELETE CASCADE,
                channel TEXT NOT NULL,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                tags_json TEXT NOT NULL,
                price TEXT NOT NULL,
                currency TEXT NOT NULL,
                taxonomy_id INTEGER,
                who_made TEXT NOT NULL,
                when_made TEXT NOT NULL,
                is_supply INTEGER NOT NULL DEFAULT 0,
                asset_id TEXT REFERENCES product_assets(id) ON DELETE SET NULL,
                status TEXT NOT NULL DEFAULT 'DRAFT',
                adapter_payload TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS research_sources (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                url TEXT NOT NULL DEFAULT '',
                source_type TEXT NOT NULL DEFAULT 'MANUAL',
                evidence_note TEXT NOT NULL,
                accessed_at TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS opportunities (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                hypothesis TEXT NOT NULL DEFAULT '',
                demand_score REAL NOT NULL,
                competition_score REAL NOT NULL,
                profitability_score REAL NOT NULL,
                producibility_score REAL NOT NULL,
                scalability_score REAL NOT NULL,
                weighted_score REAL NOT NULL,
                evidence_source_ids TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS financial_entries (
                id TEXT PRIMARY KEY,
                entry_type TEXT NOT NULL,
                amount TEXT NOT NULL,
                currency TEXT NOT NULL,
                category TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                occurred_at TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sales_records (
                id TEXT PRIMARY KEY,
                product_id TEXT REFERENCES products(id) ON DELETE SET NULL,
                listing_id TEXT REFERENCES listings(id) ON DELETE SET NULL,
                channel TEXT NOT NULL DEFAULT 'MANUAL',
                units INTEGER NOT NULL,
                gross_revenue TEXT NOT NULL,
                platform_fees TEXT NOT NULL DEFAULT '0.00',
                refunds TEXT NOT NULL DEFAULT '0.00',
                currency TEXT NOT NULL,
                note TEXT NOT NULL DEFAULT '',
                occurred_at TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS marketing_events (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                channel TEXT NOT NULL,
                event_type TEXT NOT NULL,
                scheduled_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'PLANNED',
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS audit_events (
                id TEXT PRIMARY KEY,
                event_type TEXT NOT NULL,
                target_type TEXT NOT NULL,
                target_id TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_products_updated_at
                ON products(updated_at DESC);
            CREATE INDEX IF NOT EXISTS idx_product_versions_product
                ON product_versions(product_id, version_number DESC);
            CREATE INDEX IF NOT EXISTS idx_product_assets_product
                ON product_assets(product_id, created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_approvals_status
                ON approvals(status, created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_compliance_product
                ON compliance_reviews(product_id, reviewed_at DESC);
            CREATE INDEX IF NOT EXISTS idx_listings_updated
                ON listings(updated_at DESC);
            CREATE INDEX IF NOT EXISTS idx_research_sources_created
                ON research_sources(created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_opportunities_score
                ON opportunities(weighted_score DESC);
            CREATE INDEX IF NOT EXISTS idx_financial_entries_date
                ON financial_entries(occurred_at DESC);
            CREATE INDEX IF NOT EXISTS idx_sales_records_date
                ON sales_records(occurred_at DESC);
            CREATE INDEX IF NOT EXISTS idx_marketing_events_date
                ON marketing_events(scheduled_at);
            CREATE INDEX IF NOT EXISTS idx_audit_events_created
                ON audit_events(created_at DESC);
            """
        )
