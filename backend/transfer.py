"""One-time transfer of a stopped SQLite installation to a fresh PostgreSQL schema."""

import argparse
from pathlib import Path

from app.db import engine
from app.models import Base
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import URL


def copy_records(source, target):
    def revision(conn):
        return conn.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()

    if revision(source) != revision(target):
        raise ValueError("Schema revisions differ")
    tables = Base.metadata.sorted_tables
    for table in tables:
        if target.scalar(select(func.count()).select_from(table)):
            raise ValueError("Destination must be empty")
    for table in tables:
        if table.name in ("sessions", "invitations", "account_tokens"):
            continue
        result = source.execute(select(table)).mappings()
        for batch in result.partitions(250):
            target.execute(table.insert(), [dict(row) for row in batch])
        count = select(func.count()).select_from(table)
        if target.scalar(count) != source.scalar(count):
            raise ValueError(f"Count mismatch for {table.name}")
        if target.dialect.name == "postgresql":
            # Only fixed SQLAlchemy metadata names are used here.
            maximum = target.scalar(select(func.max(table.c.id)))
            if maximum:
                target.execute(
                    text(
                        "SELECT setval(pg_get_serial_sequence(:table,'id'),:maximum,true)"
                    ),
                    {"table": table.name, "maximum": maximum},
                )
    print("Row counts verified. Sessions, invitations and account tokens excluded.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    if engine.dialect.name != "postgresql" or not args.source.is_file():
        raise SystemExit(
            "Provide a SQLite backup file and set DATABASE_URL to a fresh PostgreSQL database"
        )
    source = create_engine(URL.create("sqlite", database=str(args.source.resolve())))
    with source.connect() as src, engine.begin() as dst:
        src.exec_driver_sql("PRAGMA query_only=ON")
        copy_records(src, dst)


if __name__ == "__main__":
    main()
