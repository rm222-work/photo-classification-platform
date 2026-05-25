import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class SubmissionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    age: int = Field(ge=0, le=150)
    place_of_living: str = Field(min_length=1, max_length=255)
    gender: str = Field(min_length=1, max_length=50)
    country_of_origin: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=5000)


class ClassificationResult(BaseModel):
    photo_valid: bool
    contains_person: bool
    image_quality: Literal["low", "medium", "high"]
    dominant_colors: list[str]
    category: Literal["portrait", "landscape", "document", "other"]


class SubmissionResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    name: str
    age: int
    place_of_living: str
    gender: str
    country_of_origin: str
    description: str | None
    photo_object_key: str
    photo_url: str | None = None
    classification_result: ClassificationResult | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PaginatedSubmissionResponse(BaseModel):
    items: list[SubmissionResponse]
    total: int
    page: int
    page_size: int
    pages: int


class AdminSubmissionFilter(BaseModel):
    age_min: int | None = Field(default=None, ge=0, le=150)
    age_max: int | None = Field(default=None, ge=0, le=150)
    gender: str | None = None
    place_of_living: str | None = None
    country_of_origin: str | None = None
    created_from: datetime | None = None
    created_to: datetime | None = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
