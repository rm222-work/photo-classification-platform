import io
import uuid

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from PIL import Image
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database import Base, get_db
from app.main import create_app

TEST_DATABASE_URL = (
    "postgresql+asyncpg://postgres:testpassword@localhost:5432/submission_test"
)

# ─── Fake user data ────────────────────────────────────────────────────────────

FAKE_USER_ID = str(uuid.uuid4())
FAKE_ADMIN_ID = str(uuid.uuid4())

FAKE_USER = {"id": FAKE_USER_ID, "email": "user@test.com", "role": "user"}
FAKE_ADMIN = {"id": FAKE_ADMIN_ID, "email": "admin@test.com", "role": "admin"}


# ─── Database fixtures ─────────────────────────────────────────────────────────

@pytest_asyncio.fixture(scope="session")
async def test_engine():
    eng = create_async_engine(TEST_DATABASE_URL, echo=False)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield eng
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await eng.dispose()


@pytest_asyncio.fixture
async def db_session(test_engine):
    session_factory = async_sessionmaker(test_engine, expire_on_commit=False)
    async with session_factory() as session:
        yield session
        await session.rollback()


# ─── HTTP client fixtures ──────────────────────────────────────────────────────

def _make_client(app, db_session, auth_user: dict):
    from app.routes import get_current_user

    async def override_get_db():
        yield db_session

    async def override_get_current_user():
        return auth_user

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user
    return app


@pytest_asyncio.fixture
async def user_client(db_session):
    app = create_app()
    _make_client(app, db_session, FAKE_USER)
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def admin_client(db_session):
    app = create_app()
    _make_client(app, db_session, FAKE_ADMIN)
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def unauth_client(db_session):
    app = create_app()

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        yield ac
    app.dependency_overrides.clear()


# ─── Image fixtures ────────────────────────────────────────────────────────────

@pytest.fixture
def small_png_bytes() -> bytes:
    """1x1 red pixel PNG — minimal valid image for upload tests."""
    buf = io.BytesIO()
    img = Image.new("RGB", (1, 1), color=(255, 0, 0))
    img.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture
def medium_jpeg_bytes() -> bytes:
    """800x600 JPEG for quality classification tests."""
    buf = io.BytesIO()
    img = Image.new("RGB", (800, 600), color=(100, 150, 200))
    img.save(buf, format="JPEG")
    return buf.getvalue()


@pytest.fixture
def large_jpeg_bytes() -> bytes:
    """1600x1200 JPEG — crosses the 2MP threshold for 'high' quality."""
    buf = io.BytesIO()
    img = Image.new("RGB", (1600, 1200), color=(50, 100, 150))
    img.save(buf, format="JPEG")
    return buf.getvalue()


@pytest.fixture
def landscape_jpeg_bytes() -> bytes:
    """Wide aspect ratio image for landscape category test."""
    buf = io.BytesIO()
    img = Image.new("RGB", (1920, 800), color=(200, 200, 100))
    img.save(buf, format="JPEG")
    return buf.getvalue()


@pytest.fixture
def portrait_jpeg_bytes() -> bytes:
    """Tall aspect ratio image for portrait category test."""
    buf = io.BytesIO()
    img = Image.new("RGB", (400, 800), color=(100, 200, 150))
    img.save(buf, format="JPEG")
    return buf.getvalue()


@pytest.fixture
def invalid_bytes() -> bytes:
    return b"this is not an image file at all"


# ─── Submission form helper ────────────────────────────────────────────────────

def submission_form(photo_bytes: bytes, filename: str = "test.png") -> dict:
    return {
        "name": "Jane Doe",
        "age": "28",
        "place_of_living": "Berlin",
        "gender": "female",
        "country_of_origin": "Germany",
        "description": "A test submission",
    }
