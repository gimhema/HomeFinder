"""
대중교통 이동시간 계산기.

흐름:
  1. 카카오 로컬 API로 집/직장 주변 가장 가까운 정류장/역을 검색
  2. ODsay Lab API로 두 정류장 간 대중교통 최단 경로 및 이동시간을 계산
  3. 도보 이동시간을 더해 총 이동시간을 반환

API 문서:
  - 카카오 로컬 (키워드 검색): https://developers.kakao.com/docs/latest/ko/local/dev-guide#search-by-keyword
  - ODsay (경로 탐색):         https://lab.odsay.com/guide/releaseReference#searchPubTransPathT
  - ODsay (근처 정거장):        https://lab.odsay.com/guide/releaseReference#searchNearStation
"""

from src.config import (
    KAKAO_LOCAL_API_URL,
    KAKAO_REST_API_KEY,
    ODSAY_API_KEY,
    ODSAY_API_URL,
)
from src.models import Coordinates, TransitInfo, TransitStop

import httpx

_WALK_SPEED_M_PER_MIN = 67  # 도보 평균 속도 약 4km/h


class TransitCalculator:
    def __init__(self):
        self._client = httpx.Client(timeout=10.0)

    def calculate(self, home: Coordinates, workplace: Coordinates) -> TransitInfo | None:
        """
        집과 직장 좌표를 받아 대중교통 이동시간을 계산한다.
        API 키가 없으면 None을 반환한다.
        """
        if not KAKAO_REST_API_KEY or not ODSAY_API_KEY:
            return None

        home_stop = self._find_nearest_stop(home)
        work_stop = self._find_nearest_stop(workplace)
        if not home_stop or not work_stop:
            return None

        route = self._get_transit_route(home_stop.coords, work_stop.coords)
        if not route:
            return None

        transit_time = route["totalTime"]
        walk_time = (
            _walk_minutes(home_stop.distance_m)
            + _walk_minutes(work_stop.distance_m)
        )

        return TransitInfo(
            home_stop=home_stop,
            work_stop=work_stop,
            transit_time_min=transit_time,
            total_time_min=transit_time + walk_time,
            route_summary=route["summary"],
        )

    # ------------------------------------------------------------------
    # 내부 메서드
    # ------------------------------------------------------------------

    def _find_nearest_stop(self, coords: Coordinates) -> TransitStop | None:
        """
        ODsay searchNearStation으로 주어진 좌표 반경 500m 내
        가장 가까운 정류장/역을 반환한다.
        """
        resp = self._client.get(
            f"{ODSAY_API_URL}/searchNearStation",
            params={
                "lang": 0,
                "x": coords.lon,
                "y": coords.lat,
                "radius": 500,
                "stationClass": 2,  # 1=버스, 2=전체
                "apiKey": ODSAY_API_KEY,
            },
        )
        if resp.status_code != 200:
            return None

        stations = resp.json().get("result", {}).get("station", [])
        if not stations:
            return None

        nearest = stations[0]
        stop_type = "지하철역" if nearest.get("type") == 2 else "버스정류장"

        return TransitStop(
            name=nearest["stationName"],
            stop_type=stop_type,
            coords=Coordinates(float(nearest["y"]), float(nearest["x"])),
            distance_m=int(nearest.get("distance", 0)),
        )

    def _get_transit_route(
        self, origin: Coordinates, destination: Coordinates
    ) -> dict | None:
        """
        ODsay searchPubTransPathT로 두 지점 간 대중교통 경로를 조회한다.
        반환: {"totalTime": int, "summary": str} | None
        """
        resp = self._client.get(
            f"{ODSAY_API_URL}/searchPubTransPathT",
            params={
                "SX": origin.lon,
                "SY": origin.lat,
                "EX": destination.lon,
                "EY": destination.lat,
                "apiKey": ODSAY_API_KEY,
            },
        )
        if resp.status_code != 200:
            return None

        paths = (
            resp.json()
            .get("result", {})
            .get("path", [])
        )
        if not paths:
            return None

        best = paths[0]["info"]
        summary = _build_route_summary(paths[0].get("subPath", []))

        return {
            "totalTime": int(best.get("totalTime", 0)),
            "summary": summary,
        }

    def close(self):
        self._client.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


# ------------------------------------------------------------------
# 유틸
# ------------------------------------------------------------------

def _walk_minutes(distance_m: int) -> int:
    return max(1, round(distance_m / _WALK_SPEED_M_PER_MIN))


def _build_route_summary(sub_paths: list[dict]) -> str:
    """경로 세부 구간에서 요약 문자열을 생성한다. 예: '2호선 → 버스 471'"""
    parts = []
    for sp in sub_paths:
        traffic_type = sp.get("trafficType")
        if traffic_type == 1:  # 지하철
            lane = sp.get("lane", [{}])[0]
            parts.append(lane.get("name", "지하철"))
        elif traffic_type == 2:  # 버스
            lane = sp.get("lane", [{}])[0]
            parts.append(f"버스 {lane.get('busNo', '')}")
    return " → ".join(parts) if parts else "경로 정보 없음"
