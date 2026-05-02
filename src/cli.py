"""
HomeFinder CLI.

사용 예:
  python main.py search \\
    --region "서울시 마포구 합정동" \\
    --workplace "서울시 강남구 테헤란로 152" \\
    --trade-type 전세 \\
    --min-price 10000 \\
    --max-price 30000 \\
    --max-transit 60
"""

from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from src.models import PropertyType, SearchParams, TradeType
from src.scrapers.kakao import KakaoScraper
from src.scrapers.naver import NaverScraper
from src.transit.calculator import TransitCalculator

app = typer.Typer(help="출퇴근 거리를 고려한 집찾기 프로그램")
console = Console()

_TRADE_TYPE_MAP = {t.value: t for t in TradeType}
_PROPERTY_TYPE_MAP = {t.value: t for t in PropertyType}


@app.command()
def search(
    region: str = typer.Option(..., "--region", "-r", help="검색 지역 (예: 서울시 마포구 합정동)"),
    workplace: str = typer.Option(..., "--workplace", "-w", help="직장 주소"),
    trade_type: str = typer.Option("전세", "--trade-type", "-t", help="거래 유형: 매매 | 전세 | 월세"),
    min_price: Optional[int] = typer.Option(None, "--min-price", help="최소 가격 (만원)"),
    max_price: Optional[int] = typer.Option(None, "--max-price", help="최대 가격 (만원)"),
    max_transit: Optional[int] = typer.Option(None, "--max-transit", help="최대 이동시간 (분)"),
    sources: str = typer.Option("naver,kakao", "--sources", "-s", help="검색 출처 (naver, kakao)"),
):
    parsed_trade = _TRADE_TYPE_MAP.get(trade_type)
    if not parsed_trade:
        console.print(f"[red]알 수 없는 거래 유형: {trade_type}[/red]")
        raise typer.Exit(1)

    params = SearchParams(
        region=region,
        workplace=workplace,
        trade_type=parsed_trade,
        min_price_man=min_price,
        max_price_man=max_price,
        max_transit_min=max_transit,
    )

    active_sources = [s.strip() for s in sources.split(",")]

    console.print(f"\n[bold cyan]HomeFinder[/bold cyan] — {region} 매물 검색 중...\n")

    listings = []

    if "naver" in active_sources:
        with NaverScraper() as scraper:
            console.print("[yellow]네이버 부동산 크롤링 중...[/yellow]")
            listings += scraper.search(params)

    if "kakao" in active_sources:
        with KakaoScraper() as scraper:
            console.print("[yellow]카카오 부동산 크롤링 중...[/yellow]")
            listings += scraper.search(params)

    if not listings:
        console.print("[red]검색 결과가 없습니다.[/red]")
        raise typer.Exit()

    console.print(f"\n총 [bold]{len(listings)}[/bold]건 수집. 이동시간 계산 중...\n")

    # 대중교통 이동시간 계산
    with TransitCalculator() as calc:
        workplace_coords = _geocode_workplace(workplace)
        if workplace_coords:
            for listing in listings:
                if listing.coords:
                    listing.transit = calc.calculate(listing.coords, workplace_coords)
        else:
            console.print("[yellow]직장 주소 좌표 변환 실패 — 이동시간 계산을 건너뜁니다.[/yellow]")

    # 필터: 최대 이동시간
    if max_transit is not None:
        listings = [
            l for l in listings
            if l.transit is None or l.transit.total_time_min <= max_transit
        ]

    # 정렬: 이동시간 짧은 순, 이동시간 없는 경우 뒤로
    listings.sort(key=lambda l: l.transit.total_time_min if l.transit else 9999)

    _print_results(listings, params)


def _geocode_workplace(address: str):
    """직장 주소를 좌표로 변환한다. (카카오 로컬 API)"""
    from src.config import KAKAO_LOCAL_API_URL, KAKAO_REST_API_KEY

    if not KAKAO_REST_API_KEY:
        return None

    import httpx

    try:
        resp = httpx.get(
            f"{KAKAO_LOCAL_API_URL}/search/address.json",
            params={"query": address},
            headers={"Authorization": f"KakaoAK {KAKAO_REST_API_KEY}"},
            timeout=5.0,
        )
        docs = resp.json().get("documents", [])
        if docs:
            from src.models import Coordinates
            return Coordinates(float(docs[0]["y"]), float(docs[0]["x"]))
    except Exception:
        pass
    return None


def _print_results(listings, params: SearchParams) -> None:
    table = Table(title=f"{params.region} 매물 검색 결과", show_lines=True)
    table.add_column("출처", style="dim", width=6)
    table.add_column("매물명", width=20)
    table.add_column("주소", width=22)
    table.add_column("유형", width=10)
    table.add_column("가격", justify="right", width=14)
    table.add_column("면적(m²)", justify="right", width=8)
    table.add_column("층", width=8)
    table.add_column("이동시간", justify="right", width=10)
    table.add_column("경로 요약", width=22)

    for l in listings:
        price_str = _format_price(l)
        transit_str = f"{l.transit.total_time_min}분" if l.transit else "-"
        route_str = l.transit.route_summary if l.transit else "-"

        table.add_row(
            l.source,
            l.title or "-",
            l.address or "-",
            l.property_type.value,
            price_str,
            f"{l.area_m2:.1f}" if l.area_m2 else "-",
            l.floor or "-",
            transit_str,
            route_str,
        )

    console.print(table)


def _format_price(listing) -> str:
    if listing.trade_type == TradeType.MONTHLY and listing.monthly_rent_man:
        return f"{listing.price_man:,} / {listing.monthly_rent_man:,}"
    return f"{listing.price_man:,}"
