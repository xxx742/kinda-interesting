"""Schema entry point for the standalone SQLite snapshot."""

from pathlib import Path

SCHEMA_VERSION = 2


def create_research_schema(connection):
    # Execute separately so a migration can commit DDL and data together.
    ddl = Path(__file__).with_name("research_schema.sql").read_text(encoding="utf-8")
    for statement in ddl.split(";"):
        if statement.strip():
            connection.execute(statement)


def create_schema(connection):
    connection.executescript(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))
    create_research_schema(connection)
    connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
