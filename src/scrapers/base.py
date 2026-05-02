import time
from abc import ABC, abstractmethod

import httpx

from src.config import REQUEST_DELAY_SEC, SCRAPER_HEADERS
from src.models import Listing, SearchParams


class BaseScraper(ABC):
    def __init__(self):
        self._client = httpx.Client(
            headers=SCRAPER_HEADERS,
            follow_redirects=True,
            timeout=10.0,
        )

    def _get(self, url: str, params: dict | None = None) -> httpx.Response:
        time.sleep(REQUEST_DELAY_SEC)
        return self._client.get(url, params=params)

    @abstractmethod
    def search(self, params: SearchParams) -> list[Listing]:
        """검색 조건에 맞는 매물 목록을 반환한다."""
        ...

    def close(self):
        self._client.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
