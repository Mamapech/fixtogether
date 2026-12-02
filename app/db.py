from contextlib import contextmanager

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.config import DATABASE_URL

_pool = None


def get_pool():
    global _pool
    if _pool is None or _pool.closed:
        _pool = ConnectionPool(DATABASE_URL, min_size=1, max_size=10, open=True, kwargs={"row_factory": dict_row})
    return _pool


def open_pool():
    get_pool()


def close_pool():
    global _pool
    if _pool is not None and not _pool.closed:
        _pool.close()
    _pool = None


@contextmanager
def transaction():
    with get_pool().connection() as conn:
        with conn.transaction():
            yield conn


def fetch_all(sql, params=None):
    with get_pool().connection() as conn:
        return conn.execute(sql, params).fetchall()


def fetch_one(sql, params=None):
    with get_pool().connection() as conn:
        return conn.execute(sql, params).fetchone()
