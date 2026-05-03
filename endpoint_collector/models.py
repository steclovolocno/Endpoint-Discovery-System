"""Модели данных проекта.

Определяет :class:`Endpoint`, :class:`Resource` и вспомогательные перечисления.
Используется pydantic v2 — для валидации и сериализации в JSON.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class SourceType(str, Enum):
    HTML = "html"
    JAVASCRIPT = "javascript"
    SITEMAP = "sitemap"
    ROBOTS = "robots"
    DYNAMIC = "dynamic"
    REGEX = "regex"
    REDIRECT = "redirect"
    FUZZING = "fuzzing"


class RequestType(str, Enum):
    LINK = "link"
    FORM = "form"
    FETCH = "fetch"
    XHR = "xhr"
    AXIOS = "axios"
    AXIOS_INSTANCE = "axios_instance"
    KY = "ky"
    GOT = "got"
    JQUERY_AJAX = "jquery_ajax"
    ANGULAR_HTTP = "angular_http"
    WEBSOCKET = "websocket"
    EVENTSOURCE = "eventsource"
    STATIC_RESOURCE = "static_resource"
    API_CALL = "api_call"
    UNKNOWN = "unknown"


class Confidence(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class ResourceStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    PROCESSED = "processed"
    SKIPPED = "skipped"
    ERROR = "error"


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Endpoint(BaseModel):
    """Описывает обнаруженную конечную точку."""

    model_config = ConfigDict(use_enum_values=True)

    url: str
    path: str = ""
    domain: str = ""
    method: str = "GET"
    query_params: List[str] = Field(default_factory=list)
    body_params: List[str] = Field(default_factory=list)
    headers: List[str] = Field(default_factory=list)
    content_type: Optional[str] = None

    source: Optional[str] = None
    source_type: SourceType = SourceType.HTML
    request_type: RequestType = RequestType.LINK

    depth: int = 0
    confidence: Confidence = Confidence.HIGH
    is_internal: bool = True
    line: Optional[int] = None
    raw_value: Optional[str] = None
    normalized_url: Optional[str] = None
    discovered_at: datetime = Field(default_factory=_now)

    extra: Dict[str, Any] = Field(default_factory=dict)

    def dedup_key(self) -> str:
        """Ключ для дедубликации одинаковых конечных точек."""
        url = self.normalized_url or self.url
        method = (self.method or "GET").upper()
        return f"{method} {url}"


class Resource(BaseModel):
    """Описание загруженного/обнаруженного ресурса."""

    model_config = ConfigDict(use_enum_values=True)

    url: str
    normalized_url: Optional[str] = None
    depth: int = 0
    status: ResourceStatus = ResourceStatus.PENDING
    content_type: Optional[str] = None
    source_url: Optional[str] = None
    discovered_by: SourceType = SourceType.HTML
    http_status: Optional[int] = None
    headers: Dict[str, str] = Field(default_factory=dict)
    redirect_chain: List[str] = Field(default_factory=list)
    body_hash: Optional[str] = None
    error: Optional[str] = None
    processed_at: Optional[datetime] = None
