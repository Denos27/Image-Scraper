"""Pydantic schemas of the API."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

SourceName = Literal["auto", "duckduckgo", "bing", "wikimedia", "google", "openverse"]
SafeLevel = Literal["off", "moderate", "strict"]


class ImageResult(BaseModel):
    title: str = ""
    image_url: str
    thumbnail_url: str = ""
    page_url: str = ""
    source: str = ""
    width: int | None = None
    height: int | None = None


class SearchResponse(BaseModel):
    query: str
    count: int
    results: list[ImageResult]


class DownloadRequest(BaseModel):
    query: str = Field(min_length=1, max_length=300)
    limit: int = Field(default=3, ge=1, le=10)
    source: SourceName = "auto"
    safe: SafeLevel = "moderate"


class DownloadedImage(ImageResult):
    local_path: str = ""
    content_type: str = ""
    size_bytes: int = 0


class DownloadResponse(BaseModel):
    query: str
    count: int
    images: list[DownloadedImage]


class BestRequest(BaseModel):
    query: str = Field(min_length=1, max_length=300)
    limit: int = Field(default=8, ge=2, le=10)
    source: SourceName = "auto"
    safe: SafeLevel = "moderate"
    model: str | None = None
    provider: str | None = None
    download: bool = False
