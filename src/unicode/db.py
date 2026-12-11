"""Database access: connection pool and explicit transactions.

Services receive a `DictConnection` as a parameter and never open transactions
themselves; the caller decides the transaction boundaries (see docs/architecture/database.md).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from urllib.parse import urlsplit

from psycopg import Connection
from psycopg.rows import DictRow, dict_row
from psycopg_pool import ConnectionPool

from unicode.config import get_settings

DictConnection = Connection[DictRow]
DictPool = ConnectionPool[DictConnection]

_pool: DictPool | None = None


def describe_database_target(conninfo: str) -> str:
    """Return a credential-free `host:port/dbname` label for diagnostics."""
    parsed = urlsplit(conninfo)
    if parsed.hostname:
        port = f":{parsed.port}" if parsed.port else ""
        dbname = parsed.path.lstrip("/")
        suffix = f"/{dbname}" if dbname else ""
        return f"{parsed.hostname}{port}{suffix}"
    return "PostgreSQL"


def create_pool(
    conninfo: str,
    *,
    min_size: int = 1,
    max_size: int = 10,
    timeout: float = 30.0,
) -> DictPool:
    """Create and open a pool whose connections return rows as dicts."""
    return ConnectionPool(
        conninfo,
        connection_class=DictConnection,
        kwargs={"row_factory": dict_row},
        min_size=min_size,
        max_size=max_size,
        timeout=timeout,
        open=True,
        name="unicode",
    )


def verify_pool_connection(pool: DictPool, *, timeout: float = 5.0) -> None:
    """Verify the pool can reach and query PostgreSQL within `timeout` seconds."""
    try:
        pool.wait(timeout=timeout)
        with pool.connection(timeout=timeout) as conn:
            conn.execute("SELECT 1").fetchone()
    except Exception as exc:
        target = describe_database_target(str(pool.conninfo))
        raise RuntimeError(
            f"Não foi possível conectar ao PostgreSQL em {target}. "
            "Verifique se o container está ativo (`docker compose up -d --wait postgres`), "
            "se a porta em `.env` coincide com `UNICODE_PG_PORT` e se as migrations foram "
            f"aplicadas (`uv run alembic upgrade head`). Detalhe: {exc}"
        ) from exc


def get_pool() -> DictPool:
    """Return the process-wide pool, creating it from Settings on first use.

    Not thread-safe on first call: the daemon must call it once at startup.
    """
    global _pool
    if _pool is None:
        settings = get_settings()
        _pool = create_pool(
            settings.database_url,
            min_size=settings.db_pool_min_size,
            max_size=settings.db_pool_max_size,
        )
    return _pool


def close_pool() -> None:
    """Close the process-wide pool (no-op if it was never created)."""
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


@contextmanager
def transaction(pool: DictPool | None = None) -> Iterator[DictConnection]:
    """Borrow a connection and run the block in one transaction.

    COMMIT on normal exit; ROLLBACK and re-raise on exception.
    """
    with (pool or get_pool()).connection() as conn, conn.transaction():
        yield conn
