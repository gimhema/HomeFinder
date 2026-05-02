"""
네이버 부동산 (m.land.naver.com) 스크래퍼.

내부 모바일 API를 역공학해 JSON으로 매물을 가져온다.
엔드포인트:
  - 지역 코드 조회: GET /map/getRegion
  - 매물 목록:     GET /article/articleList
"""

from src.config import NAVER_LAND_API_URL
from src.models import (
    Coordinates,
    Listing,
    PropertyType,
    SearchParams,
    TradeType,
)
from src.scrapers.base import BaseScraper

# 네이버 부동산 내부 코드 매핑
_TRADE_TYPE_CODE: dict[TradeType, str] = {
    TradeType.SALE: "A1",
    TradeType.JEONSE: "B1",
    TradeType.MONTHLY: "B2",
}

_PROPERTY_TYPE_CODE: dict[PropertyType, str] = {
    PropertyType.APARTMENT: "APT",
    PropertyType.OFFICETEL: "OPST",
    PropertyType.VILLA: "VL",
    PropertyType.SINGLE_HOUSE: "DDDGG",
}

_PROPERTY_TYPE_REVERSE: dict[str, PropertyType] = {
    v: k for k, v in _PROPERTY_TYPE_CODE.items()
}


class NaverScraper(BaseScraper):
    def search(self, params: SearchParams) -> list[Listing]:
        region_info = self._get_region_info(params.region)
        if not region_info:
            return []

        raw_articles = self._fetch_articles(region_info, params)
        return [self._parse(a, params) for a in raw_articles if a]

    # ------------------------------------------------------------------
    # 내부 메서드
    # ------------------------------------------------------------------

    def _get_region_info(self, region: str) -> dict | None:
        """지역명으로 네이버 부동산 지역 코드 및 바운딩 박스를 조회한다."""
        resp = self._get(
            f"{NAVER_LAND_API_URL}/map/getRegion",
            params={"query": region},
        )
        if resp.status_code != 200:
            return None

        data = resp.json()
        # 응답 구조: {"result": {"city": [...], "dong": [...], ...}}
        # 가장 정확한 결과(첫 번째 동 단위)를 반환
        result = data.get("result", {})
        candidates = result.get("dong") or result.get("city") or []
        return candidates[0] if candidates else None

    def _fetch_articles(self, region_info: dict, params: SearchParams) -> list[dict]:
        """매물 목록 API를 호출해 원시 JSON 목록을 반환한다."""
        trade_code = _TRADE_TYPE_CODE[params.trade_type]
        property_codes = ":".join(
            _PROPERTY_TYPE_CODE[pt]
            for pt in params.property_types
            if pt in _PROPERTY_TYPE_CODE
        )

        query: dict = {
            "rletTypeCd": property_codes,
            "tradeTypeCd": trade_code,
            "cortarNo": region_info.get("cortarNo", ""),
            "lat": region_info.get("lat", ""),
            "lon": region_info.get("lon", ""),
            "btm": region_info.get("btm", ""),
            "lft": region_info.get("lft", ""),
            "top": region_info.get("top", ""),
            "rgt": region_info.get("rgt", ""),
            "zoom": "15",
            "bildCount": "0",
        }

        if params.min_price_man is not None:
            query["dprcMin"] = str(params.min_price_man)
        if params.max_price_man is not None:
            query["dprcMax"] = str(params.max_price_man)

        resp = self._get(f"{NAVER_LAND_API_URL}/article/articleList", params=query)
        if resp.status_code != 200:
            return []

        return resp.json().get("result", {}).get("list", [])

    def _parse(self, raw: dict, params: SearchParams) -> Listing | None:
        try:
            price_str: str = raw.get("prc", "0").replace(",", "")
            monthly_str: str | None = raw.get("rentPrc")

            lat = raw.get("lat")
            lon = raw.get("lon")
            coords = Coordinates(float(lat), float(lon)) if lat and lon else None

            prop_code = raw.get("rletTypeCd", "")
            prop_type = _PROPERTY_TYPE_REVERSE.get(prop_code, PropertyType.APARTMENT)

            article_id = str(raw.get("atclNo", ""))
            url = f"https://land.naver.com/article/info/{article_id}"

            return Listing(
                source="naver",
                article_id=article_id,
                title=raw.get("atclNm", ""),
                address=raw.get("cortarAdres", ""),
                property_type=prop_type,
                trade_type=params.trade_type,
                price_man=int(price_str) if price_str else 0,
                monthly_rent_man=int(monthly_str.replace(",", "")) if monthly_str else None,
                area_m2=float(raw.get("spc1", 0) or 0),
                floor=raw.get("flrInfo"),
                description=raw.get("tagList"),
                coords=coords,
                url=url,
            )
        except (KeyError, ValueError, TypeError):
            return None
