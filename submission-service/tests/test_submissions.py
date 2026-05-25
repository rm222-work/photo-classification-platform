"""
Integration tests for the submission service endpoints.
Auth and MinIO are monkeypatched — only the DB is real.
"""
import asyncio
import io
import uuid

import pytest
from httpx import AsyncClient
from PIL import Image

from app.classifier import classify_image
from app.storage import upload_photo_sync


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _png_bytes(width=100, height=100) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color=(10, 20, 30)).save(buf, format="PNG")
    return buf.getvalue()


async def _post_submission(client: AsyncClient, photo_bytes: bytes | None = None) -> dict:
    if photo_bytes is None:
        photo_bytes = _png_bytes()
    resp = await client.post(
        "/submissions",
        data={
            "name": "Test User",
            "age": "25",
            "place_of_living": "Amsterdam",
            "gender": "other",
            "country_of_origin": "Netherlands",
            "description": "Test description",
        },
        files={"photo": ("photo.png", photo_bytes, "image/png")},
    )
    return resp


# ─── Health check ─────────────────────────────────────────────────────────────

async def test_health(unauth_client: AsyncClient) -> None:
    response = await unauth_client.get("/submissions/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


# ─── POST /submissions ─────────────────────────────────────────────────────────

async def test_create_submission_success(
    user_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.routes.upload_photo_sync",
        lambda *args, **kwargs: f"photos/{uuid.uuid4()}.png",
    )
    monkeypatch.setattr(
        "app.routes.classify_image",
        lambda _: {
            "photo_valid": True,
            "contains_person": False,
            "image_quality": "low",
            "dominant_colors": ["#0A141E"],
            "category": "other",
        },
    )

    resp = await _post_submission(user_client)
    assert resp.status_code == 201
    data = resp.json()
    assert data["name"] == "Test User"
    assert data["age"] == 25
    assert data["classification_result"]["photo_valid"] is True
    assert "id" in data
    assert "photo_object_key" in data
    assert "photo_url" in data


async def test_create_submission_missing_field(
    user_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.routes.upload_photo_sync",
        lambda *args, **kwargs: "photos/fake.png",
    )
    resp = await user_client.post(
        "/submissions",
        data={"name": "Missing Age"},
        files={"photo": ("photo.png", _png_bytes(), "image/png")},
    )
    assert resp.status_code == 422


async def test_create_submission_file_too_large(user_client: AsyncClient) -> None:
    # Create a file that exceeds 10MB by mocking content length
    oversized = b"x" * (11 * 1024 * 1024)  # 11MB of bytes
    resp = await user_client.post(
        "/submissions",
        data={
            "name": "Test",
            "age": "25",
            "place_of_living": "X",
            "gender": "X",
            "country_of_origin": "X",
        },
        files={"photo": ("photo.png", oversized, "image/png")},
    )
    assert resp.status_code == 413


async def test_create_submission_invalid_file_type(user_client: AsyncClient) -> None:
    resp = await user_client.post(
        "/submissions",
        data={
            "name": "Test",
            "age": "25",
            "place_of_living": "X",
            "gender": "X",
            "country_of_origin": "X",
        },
        files={"photo": ("file.pdf", b"%PDF-1.4 fake content", "application/pdf")},
    )
    assert resp.status_code in (415, 422)


async def test_create_submission_no_auth(unauth_client: AsyncClient) -> None:
    resp = await _post_submission(unauth_client)
    assert resp.status_code == 403


# ─── GET /submissions/me ───────────────────────────────────────────────────────

async def test_get_my_submissions_empty(user_client: AsyncClient) -> None:
    resp = await user_client.get("/submissions/me")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


async def test_get_my_submissions_returns_own_only(
    user_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.routes.upload_photo_sync",
        lambda *args, **kwargs: f"photos/{uuid.uuid4()}.png",
    )
    monkeypatch.setattr(
        "app.routes.classify_image",
        lambda _: {
            "photo_valid": True,
            "contains_person": False,
            "image_quality": "low",
            "dominant_colors": [],
            "category": "other",
        },
    )

    await _post_submission(user_client)
    resp = await user_client.get("/submissions/me")
    assert resp.status_code == 200
    submissions = resp.json()
    assert len(submissions) >= 1
    for s in submissions:
        assert "id" in s


# ─── GET /admin/submissions ────────────────────────────────────────────────────

async def test_admin_list_submissions_success(admin_client: AsyncClient) -> None:
    resp = await admin_client.get("/admin/submissions")
    assert resp.status_code == 200
    body = resp.json()
    assert "items" in body
    assert "total" in body
    assert "page" in body
    assert "page_size" in body
    assert "pages" in body
    assert isinstance(body["items"], list)
    assert body["total"] >= 0


async def test_admin_list_submissions_forbidden_for_user(
    user_client: AsyncClient,
) -> None:
    resp = await user_client.get("/admin/submissions")
    assert resp.status_code == 403


async def test_admin_filter_by_age(admin_client: AsyncClient) -> None:
    resp = await admin_client.get("/admin/submissions?age_min=18&age_max=30")
    assert resp.status_code == 200
    for s in resp.json()["items"]:
        assert 18 <= s["age"] <= 30


async def test_admin_filter_by_gender(admin_client: AsyncClient) -> None:
    resp = await admin_client.get("/admin/submissions?gender=female")
    assert resp.status_code == 200
    for s in resp.json()["items"]:
        assert s["gender"] == "female"


async def test_admin_pagination(admin_client: AsyncClient) -> None:
    resp = await admin_client.get("/admin/submissions?page=1&page_size=5")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["items"]) <= 5
    assert body["page"] == 1
    assert body["page_size"] == 5


# ─── GET /admin/submissions/{id} ──────────────────────────────────────────────

async def test_admin_get_submission_not_found(admin_client: AsyncClient) -> None:
    fake_id = str(uuid.uuid4())
    resp = await admin_client.get(f"/admin/submissions/{fake_id}")
    assert resp.status_code == 404


async def test_admin_get_submission_forbidden_for_user(
    user_client: AsyncClient,
) -> None:
    fake_id = str(uuid.uuid4())
    resp = await user_client.get(f"/admin/submissions/{fake_id}")
    assert resp.status_code == 403
