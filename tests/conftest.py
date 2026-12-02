import os

import pytest

os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/fixtogether_test")
os.environ.setdefault("SMS_MODE", "off")


def database_ready():
    import psycopg
    try:
        psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=3).close()
        return True
    except psycopg.OperationalError:
        return False


@pytest.fixture(scope="session")
def seeded_db():
    if not database_ready():
        pytest.skip("ต่อ PostgreSQL สำหรับเทสต์ไม่ได้ (ตั้ง TEST_DATABASE_URL)")
    from scripts.setup_db import apply_schema, create_accounts
    apply_schema()
    create_accounts()
    yield
