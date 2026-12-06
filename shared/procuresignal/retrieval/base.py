"""Base provider interface for news sources."""

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from typing import Optional

import httpx
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)


class FetchFailureCode(StrEnum):
    CONFIGURATION_ERROR = "configuration_error"
    UNSAFE_URL = "unsafe_url"
    NETWORK_ERROR = "network_error"
    HTTP_STATUS = "http_status"
    TRANSIENT_HTTP_STATUS = "transient_http_status"
    RATE_LIMITED = "rate_limited"
    UNEXPECTED_CONTENT_TYPE = "unexpected_content_type"
    OVERSIZED_RESPONSE = "oversized_response"
    TOO_MANY_REDIRECTS = "too_many_redirects"
    CIRCUIT_OPEN = "circuit_open"
    PARSER_ERROR = "parser_error"


@dataclass(frozen=True, slots=True)
class FetchResult:
    content: bytes | None = None
    content_type: str | None = None
    final_url: str | None = None
    status_code: int | None = None
    failure_code: FetchFailureCode | None = None
    retry_after_seconds: float | None = None
    response_bytes: int = 0

    @property
    def ok(self) -> bool:
        return self.failure_code is None


class RetrievalFetchError(RuntimeError):
    """Structured fetch failure that never exposes response content."""

    def __init__(self, result: FetchResult) -> None:
        self.result = result
        super().__init__((result.failure_code or FetchFailureCode.NETWORK_ERROR).value)


def parse_json_response(result: FetchResult, *, total_bytes: int) -> dict:
    """Decode a fetched JSON document while retaining total provider bandwidth."""
    if not result.ok:
        raise RetrievalFetchError(replace(result, response_bytes=total_bytes))
    try:
        payload = json.loads(result.content or b"{}")
        if not isinstance(payload, dict):
            raise ValueError("provider JSON must contain an object")
        return payload
    except ValueError as exc:
        raise RetrievalFetchError(
            FetchResult(failure_code=FetchFailureCode.PARSER_ERROR, response_bytes=total_bytes)
        ) from exc


@dataclass
class RawArticle:
    """Normalized article from any source."""

    provider: str  # "newsapi", "gdelt", "rss"
    provider_article_id: Optional[str]  # ID from source
    query_group: str  # "supplier_risk", "tariff", etc.

    title: str
    description: Optional[str]
    content_snippet: Optional[str]

    article_url: str
    canonical_url: Optional[str]
    source_name: str
    source_url: Optional[str]

    published_at: datetime
    language: str = "en"

    raw_payload_json: Optional[dict] = None
    source_id: Optional[str] = None
    source_class: Optional[str] = None
    source_domains: tuple[str, ...] = ()
    source_countries: tuple[str, ...] = ()
    registry_version: Optional[str] = None
    retrieved_at: Optional[datetime] = None
    source_published_at_raw: Optional[str] = None


class NewsProvider(ABC):
    """Abstract base class for news providers."""

    def __init__(self, name: str):
        """Initialize provider.

        Args:
            name: Provider name (newsapi, gdelt, rss)
        """
        self.name = name
        self.client = httpx.AsyncClient(timeout=30.0)

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((httpx.HTTPError, TimeoutError)),
    )
    async def _get(self, url: str, params: Optional[dict] = None) -> httpx.Response:
        """Fetch a URL with exponential-backoff retry."""
        response = await self.client.get(url, params=params)
        response.raise_for_status()
        return response

    async def close(self) -> None:
        """Close HTTP client."""
        await self.client.aclose()

    @abstractmethod
    async def fetch_articles(self, query_groups: list[str]) -> list[RawArticle]:
        """Fetch articles for given query groups.

        Args:
            query_groups: List of query groups to fetch
                Example: ["supplier_risk", "tariff_changes", "logistics"]

        Returns:
            List of normalized RawArticle objects
        """
        pass

    @abstractmethod
    async def health_check(self) -> bool:
        """Check if provider is accessible.

        Returns:
            True if provider is reachable and working
        """
        pass
