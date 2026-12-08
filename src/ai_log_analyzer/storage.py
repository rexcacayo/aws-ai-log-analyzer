"""Transactional storage shared by FinOps and investigation history."""

from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from sqlite3 import DatabaseError, connect

# Serialize ledger reservations and schema migration across backend instances.
POSTGRES_LOCK = 370915720


class Connection:
    """Bind the engine's SQL parameters for the configured backend."""

    def __init__(self, connection, *, postgres: bool = False):
        self.raw = connection
        self.postgres = postgres

    def execute(self, query: str, values: tuple = ()):
        if self.postgres:
            query = query.replace("?", "%s")
        return self.raw.execute(query, values)

    def lock_for_write(self) -> None:
        if self.postgres:
            self.execute("SELECT pg_advisory_xact_lock(?)", (POSTGRES_LOCK,))
        else:
            self.execute("BEGIN IMMEDIATE")

    def usage_columns(self) -> set[str]:
        if self.postgres:
            rows = self.execute("""
                SELECT column_name FROM information_schema.columns
                WHERE table_schema = current_schema() AND table_name = 'usage'
            """)
            return {row[0] for row in rows}
        return {row[1] for row in self.execute("PRAGMA table_info(usage)")}


class Database:
    """Use managed PostgreSQL when configured and SQLite for local installs."""

    def __init__(self, path: str | Path, database_url: str | None = None):
        self.path = Path(path)
        self._database_url = database_url
        if database_url:
            if not database_url.startswith("postgresql://"):
                raise ValueError("The dashboard database URL must use PostgreSQL.")
        else:
            self.path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def connect(self, *, write: bool = False) -> Iterator[Connection]:
        if self._database_url:
            import psycopg

            try:
                with psycopg.connect(self._database_url) as raw:
                    connection = Connection(raw, postgres=True)
                    if write:
                        connection.lock_for_write()
                    yield connection
            except psycopg.Error:
                raise DatabaseError("PostgreSQL operation failed.") from None
        else:
            with closing(connect(self.path)) as raw, raw:
                connection = Connection(raw)
                if write:
                    connection.lock_for_write()
                yield connection
