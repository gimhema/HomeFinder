"""
카카오 부동산 (realestate.kakao.com) 스크래퍼.

내부 API를 역공학해 JSON으로 매물을 가져온다.
엔드포인트:
  - 매물 목록: GET /api/v2/articles
"""

from src.config import KAKAO_REALESTATE_API_URL
from src.models import (
    Coordinates,
    Listing,
    PropertyType,
    SearchParams,
    TradeType,
)
from src.scrapers.base import BaseScraper

_TRADE_TYPE_CODE: dict[TradeType, str] = {
    TradeType.SALE: "SALE",
    TradeType.JEONSE: "JEONSE",
    TradeType.MONTHLY: "MONTHLY_RENT",
}

_PROPERTY_TYPE_CODE: dict[PropertyType, str] = {
    PropertyType.APARTMENT: "APT",
    PropertyType.OFFICETEL: "OFFICETEL",
    PropertyType.VILLA: "VILLA",
    PropertyType.SINGLE_HOUSE: "DANDOK",
}

_PROPERTY_TYPE_REVERSE: dict[str, PropertyType] = {
    v: k for k, v in _PROPERTY_TYPE_CODE.items()
}


class KakaoScraper(BaseScraper):
    def __init__(self):
        super().__init__()
        # 카카오 부동산은 Referer가 없으면 403 반환
        self._client.headers.update({"Referer": "https://realestate.kakao.com/"})

    def search(self, params: SearchParams) -> list[Listing]:
        region_coords = self._geocode(params.region)
        if not region_coords:
            return []

        raw_articles = self._fetch_articles(region_coords, params)
        return [self._parse(a, params) for a in raw_articles if a]

    # ------------------------------------------------------------------
    # 내부 메서드
    # ------------------------------------------------------------------

    def _geocode(self, address: str) -> Coordinates | None:
        """카카오 로컬 API로 주소를 좌표로 변환한다."""
        from src.config import KAKAO_LOCAL_API_URL, KAKAO_REST_API_KEY

        if not KAKAO_REST_API_KEY:
            return None

        resp = self._get(
            f"{KAKAO_LOCAL_API_URL}/search/address.json",
            params={"query": address},
        )
        # Authorization 헤더는 요청 직전에 주입 (API 키 필요)
        # TODO: API 키 발급 후 self._client.headers["Authorization"] 설정
        if resp.status_code != 200:
            return None

        docs = resp.json().get("documents", [])
        if not docs:
            return None
        return Coordinates(float(docs[0]["y"]), float(docs[0]["x"]))

    def _fetch_articles(self, center: Coordinates, params: SearchParams) -> list[dict]:
        """매물 목록 API를 호출해 원시 JSON 목록을 반환한다."""
        trade_code = _TRADE_TYPE_CODE[params.trade_type]
        property_codes = [
            _PROPERTY_TYPE_CODE[pt]
            for pt in params.property_types
            if pt in _PROPERTY_TYPE_CODE
        ]

        query: dict = {
            "serviceType": ",".join(property_codes),
            "tradeType": trade_code,
            "centerLat": center.lat,
            "centerLon": center.lon,
            "page": 1,
            "size": 50,
        }

        if params.min_price_man is not None:
            query["minPrice"] = params.min_price_man
        if params.max_price_man is not None:
            query["maxPrice"] = params.max_price_man

        resp = self._get(f"{KAKAO_REALESTATE_API_URL}/articles", params=query)
        if resp.status_code != 200:
            return []

        return resp.json().get("data", {}).get("list", [])

    def _parse(self, raw: dict, params: SearchParams) -> Listing | None:
        try:
            lat = raw.get("lat")
            lon = raw.get("lon")
            coords = Coordinates(float(lat), float(lon)) if lat and lon else None

            prop_code = raw.get("serviceType", "")
            prop_type = _PROPERTY_TYPE_REVERSE.get(prop_code, PropertyType.APARTMENT)

            article_id = str(raw.get("id", ""))
            url = f"https://realestate.kakao.com/articles/{article_id}"

            return Listing(
                source="kakao",
                article_id=article_id,
                title=raw.get("name", ""),
                address=raw.get("address", ""),
                property_type=prop_type,
                trade_type=params.trade_type,
                price_man=int(raw.get("price", 0)),
                monthly_rent_man=raw.get("monthlyRent"),
                area_m2=float(raw.get("exclusiveArea", 0) or 0),
                floor=raw.get("floorInfo"),
                description=raw.get("description"),
                coords=coords,
                url=url,
            )
        except (KeyError, ValueError, TypeError):
            return None
