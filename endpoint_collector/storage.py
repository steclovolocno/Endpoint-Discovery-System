"""In-memory хранилище endpoint, ресурсов и ошибок."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List

from endpoint_collector.models import Endpoint, Resource


@dataclass
class Storage:
    endpoints: List[Endpoint] = field(default_factory=list)
    resources: Dict[str, Resource] = field(default_factory=dict)
    errors: List[Dict[str, str]] = field(default_factory=list)

    def add_endpoint(self, endpoint: Endpoint) -> None:
        self.endpoints.append(endpoint)

    def add_endpoints(self, endpoints: List[Endpoint]) -> None:
        self.endpoints.extend(endpoints)

    def upsert_resource(self, resource: Resource) -> None:
        key = resource.normalized_url or resource.url
        self.resources[key] = resource

    def add_error(self, where: str, message: str, url: str | None = None) -> None:
        self.errors.append({"where": where, "message": message, "url": url or ""})
