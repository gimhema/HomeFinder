from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class TradeType(str, Enum):
    SALE = "매매"
    JEONSE = "전세"
    MONTHLY = "월세"


class PropertyType(str, Enum):
    APARTMENT = "아파트"
    OFFICETEL = "오피스텔"
    VILLA = "연립/다세대"
    SINGLE_HOUSE = "단독/다가구"


@dataclass
class Coordinates:
    lat: float
    lon: float


@dataclass
class TransitStop:
    name: str
    stop_type: str  # "지하철역" | "버스정류장"
    coords: Coordinates
    distance_m: int  # 현재 위치에서 정류장까지 도보 거리 (미터)


@dataclass
class TransitInfo:
    home_stop: TransitStop
    work_stop: TransitStop
    transit_time_min: int       # 정류장 간 대중교통 이동시간 (분)
    total_time_min: int         # 도보 포함 총 이동시간 (분)
    route_summary: str          # 예: "2호선 → 버스 471"


@dataclass
class SearchParams:
    region: str                         # 검색 지역 (예: "서울시 마포구 합정동")
    workplace: str                      # 직장 주소 (예: "서울시 강남구 테헤란로 123")
    trade_type: TradeType = TradeType.JEONSE
    property_types: list[PropertyType] = field(
        default_factory=lambda: [PropertyType.APARTMENT, PropertyType.OFFICETEL]
    )
    min_price_man: Optional[int] = None  # 최소 가격 (만원)
    max_price_man: Optional[int] = None  # 최대 가격 (만원)
    max_transit_min: Optional[int] = None  # 최대 허용 이동시간 (분)


@dataclass
class Listing:
    source: str                  # "naver" | "kakao"
    article_id: str
    title: str
    address: str
    property_type: PropertyType
    trade_type: TradeType
    price_man: int               # 매매/전세: 해당 금액, 월세: 보증금
    monthly_rent_man: Optional[int]  # 월세일 경우 월 임대료
    area_m2: float               # 전용면적 (m²)
    floor: Optional[str]         # 예: "3/15층"
    description: Optional[str]
    coords: Optional[Coordinates]
    url: str
    transit: Optional[TransitInfo] = None
