import asyncio
import uuid
from pathlib import Path

import magic
import structlog
from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
    status,
)
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .auth_client import validate_token_and_get_user
from .classifier import classify_image
from .config import get_settings
from .database import get_db
from .models import Submission
from .schemas import AdminSubmissionFilter, PaginatedSubmissionResponse, SubmissionResponse
from .storage import delete_photo_sync, get_photo_url, upload_photo_sync

logger = structlog.get_logger(__name__)
router = APIRouter()
security = HTTPBearer()

_ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
_ALLOWED_MIME_TYPES = {"image/jpeg", "image/png", "image/webp"}


# ─── Auth dependencies ────────────────────────────────────────────────────────

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> dict:
    return await validate_token_and_get_user(credentials.credentials)


async def require_admin(
    current_user: dict = Depends(get_current_user),
) -> dict:
    if current_user.get("role") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )
    return current_user


# ─── File validation dependency ───────────────────────────────────────────────

async def validate_photo(photo: UploadFile = File(...)) -> tuple[bytes, str]:
    settings = get_settings()
    contents = await photo.read()

    if len(contents) > settings.max_upload_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds {settings.max_upload_size_mb}MB limit",
        )

    if photo.filename:
        ext = Path(photo.filename).suffix.lower()
        if ext not in _ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail=f"File extension not allowed. Use: {', '.join(_ALLOWED_EXTENSIONS)}",
            )

    # Read magic bytes to verify actual MIME type (not just the declared Content-Type)
    mime = magic.from_buffer(contents[:2048], mime=True)
    if mime not in _ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Invalid image format. Detected MIME type: {mime}",
        )

    return contents, mime


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _enrich(submission: Submission, settings) -> SubmissionResponse:
    """Convert ORM Submission to SubmissionResponse, adding photo_url."""
    resp = SubmissionResponse.model_validate(submission)
    resp.photo_url = get_photo_url(submission.photo_object_key, settings.minio_bucket)
    return resp


# ─── Submission endpoints ─────────────────────────────────────────────────────

@router.post("/submissions", response_model=SubmissionResponse, status_code=201)
async def create_submission(
    name: str = Form(..., min_length=1, max_length=255),
    age: int = Form(..., ge=0, le=150),
    place_of_living: str = Form(..., min_length=1, max_length=255),
    gender: str = Form(..., min_length=1, max_length=50),
    country_of_origin: str = Form(..., min_length=1, max_length=100),
    description: str | None = Form(default=None, max_length=5000),
    photo_validated: tuple[bytes, str] = Depends(validate_photo),
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SubmissionResponse:
    file_bytes, content_type = photo_validated
    settings = get_settings()
    object_key: str | None = None

    try:
        object_key = await asyncio.to_thread(
            upload_photo_sync, file_bytes, content_type, settings.minio_bucket
        )
        classification = await asyncio.to_thread(classify_image, file_bytes)

        submission = Submission(
            user_id=uuid.UUID(current_user["id"]),
            name=name,
            age=age,
            place_of_living=place_of_living,
            gender=gender,
            country_of_origin=country_of_origin,
            description=description,
            photo_object_key=object_key,
            classification_result=classification,
        )
        db.add(submission)
        await db.commit()
        await db.refresh(submission)

        logger.info(
            "submission_created",
            submission_id=str(submission.id),
            user_id=current_user["id"],
        )
        return _enrich(submission, settings)

    except Exception:
        # Clean up orphaned photo if DB write failed
        if object_key:
            await asyncio.to_thread(delete_photo_sync, object_key, settings.minio_bucket)
        raise


@router.get("/submissions/me", response_model=list[SubmissionResponse])
async def get_my_submissions(
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[SubmissionResponse]:
    settings = get_settings()
    result = await db.execute(
        select(Submission)
        .where(Submission.user_id == uuid.UUID(current_user["id"]))
        .order_by(Submission.created_at.desc())
    )
    return [_enrich(s, settings) for s in result.scalars().all()]


# ─── Admin endpoints ──────────────────────────────────────────────────────────

@router.get("/admin/submissions", response_model=PaginatedSubmissionResponse)
async def list_submissions(
    filters: AdminSubmissionFilter = Depends(),
    _admin: dict = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> PaginatedSubmissionResponse:
    settings = get_settings()
    base_query = select(Submission)

    if filters.age_min is not None:
        base_query = base_query.where(Submission.age >= filters.age_min)
    if filters.age_max is not None:
        base_query = base_query.where(Submission.age <= filters.age_max)
    if filters.gender:
        base_query = base_query.where(Submission.gender == filters.gender)
    if filters.place_of_living:
        base_query = base_query.where(
            Submission.place_of_living.ilike(f"%{filters.place_of_living}%")
        )
    if filters.country_of_origin:
        base_query = base_query.where(Submission.country_of_origin == filters.country_of_origin)
    if filters.created_from:
        base_query = base_query.where(Submission.created_at >= filters.created_from)
    if filters.created_to:
        base_query = base_query.where(Submission.created_at <= filters.created_to)

    # Count total matching rows before pagination
    count_result = await db.execute(
        select(func.count()).select_from(base_query.subquery())
    )
    total = count_result.scalar_one()

    offset = (filters.page - 1) * filters.page_size
    rows_result = await db.execute(
        base_query.order_by(Submission.created_at.desc())
        .offset(offset)
        .limit(filters.page_size)
    )
    items = [_enrich(s, settings) for s in rows_result.scalars().all()]

    return PaginatedSubmissionResponse(
        items=items,
        total=total,
        page=filters.page,
        page_size=filters.page_size,
        pages=max(1, -(-total // filters.page_size)),  # ceiling division
    )


@router.get("/admin/submissions/{submission_id}", response_model=SubmissionResponse)
async def get_submission(
    submission_id: uuid.UUID,
    _admin: dict = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> SubmissionResponse:
    settings = get_settings()
    submission = await db.get(Submission, submission_id)
    if submission is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Submission not found",
        )
    return _enrich(submission, settings)


@router.get("/submissions/health")
async def health() -> dict:
    return {"status": "ok", "service": "submission-service", "version": "1.0.0"}
