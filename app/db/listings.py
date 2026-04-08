"""매물 검색 (기본 필터 + Geo 검색)."""

from __future__ import annotations

import logging
from uuid import UUID

import httpx

from app.config import settings
from app.db.client import supabase
from app.models.schemas import ListingResult

logger = logging.getLogger(__name__)

# 위치 힌트 → 검색 키워드 매핑
LOCATION_HINT_MAP = {
    "역세권": ("지하철역", 500),
    "학세권": ("초등학교", 300),
    "학교 근처": ("초등학교", 300),
    "병원 근처": ("병원", 500),
    "공원 근처": ("공원", 500),
}


async def search_listings(
    tenant_id: UUID,
    deal_type: str | None = None,
    deposit_max: int | None = None,
    monthly_max: int | None = None,
    area_min_m2: float | None = None,
    location_hint: str | None = None,
    region: str | None = None,
) -> list[ListingResult]:
    """매물 검색. location_hint가 있으면 Geo 검색, 없으면 기본 필터 검색."""

    # 위치 힌트가 있으면 Geo 검색 시도
    if location_hint and region:
        geo_results = await _search_geo(
            tenant_id=tenant_id,
            location_hint=location_hint,
            region=region,
            deal_type=deal_type,
            deposit_max=deposit_max,
            area_min=area_min_m2,
        )
        if geo_results is not None:
            return geo_results

    # 기본 필터 검색
    return await _search_basic(
        tenant_id=tenant_id,
        deal_type=deal_type,
        deposit_max=deposit_max,
        monthly_max=monthly_max,
        area_min_m2=area_min_m2,
    )


async def _search_basic(
    tenant_id: UUID,
    deal_type: str | None = None,
    deposit_max: int | None = None,
    monthly_max: int | None = None,
    area_min_m2: float | None = None,
) -> list[ListingResult]:
    """기본 필터 검색."""
    query = (
        supabase.table("listings")
        .select("id, address, area_m2, floor, deposit, monthly_rent, description")
        .eq("tenant_id", str(tenant_id))
        .eq("status", "active")
    )

    if deal_type:
        query = query.eq("deal_type", deal_type)
    if deposit_max:
        query = query.lte("deposit", deposit_max)
    if monthly_max:
        query = query.lte("monthly_rent", monthly_max)
    if area_min_m2:
        query = query.gte("area_m2", area_min_m2)

    query = query.limit(5)
    result = query.execute()

    return [ListingResult(**row) for row in (result.data or [])]


async def _search_geo(
    tenant_id: UUID,
    location_hint: str,
    region: str,
    deal_type: str | None = None,
    deposit_max: int | None = None,
    area_min: float | None = None,
) -> list[ListingResult] | None:
    """위치 힌트 기반 Geo 검색. 좌표 변환 실패 시 None 반환."""
    coords = await _resolve_location(location_hint, region)
    if coords is None:
        return None

    lng, lat = coords

    # Supabase RPC로 search_listings_geo 호출
    params = {
        "p_tenant_id": str(tenant_id),
        "p_lng": lng,
        "p_lat": lat,
        "p_radius_m": 1000,
        "p_deal_type": deal_type,
        "p_deposit_max": deposit_max,
        "p_area_min": area_min,
    }

    result = supabase.rpc("search_listings_geo", params).execute()
    return [ListingResult(**row) for row in (result.data or [])]


async def _resolve_location(
    location_hint: str, region: str
) -> tuple[float, float] | None:
    """위치 힌트 → (lng, lat) 좌표 변환 (Kakao Local API)."""

    # 힌트 분류
    keyword, radius = LOCATION_HINT_MAP.get(location_hint, (location_hint, 1000))
    query = f"{region} {keyword}"

    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                "https://dapi.kakao.com/v2/local/search/keyword.json",
                params={"query": query, "radius": radius},
                headers={"Authorization": f"KakaoAK {settings.kakao_api_key}"},
                timeout=5.0,
            )
            resp.raise_for_status()
            data = resp.json()

        documents = data.get("documents", [])
        if not documents:
            # 키워드 검색 실패 시 주소 검색으로 폴백
            return await _resolve_address(region)

        doc = documents[0]
        return float(doc["x"]), float(doc["y"])
    except Exception:
        logger.exception("Kakao keyword search failed")
        return None


async def _resolve_address(address: str) -> tuple[float, float] | None:
    """주소 → (lng, lat) 좌표 변환 (Kakao 주소 검색)."""
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                "https://dapi.kakao.com/v2/local/search/address.json",
                params={"query": address},
                headers={"Authorization": f"KakaoAK {settings.kakao_api_key}"},
                timeout=5.0,
            )
            resp.raise_for_status()
            data = resp.json()

        documents = data.get("documents", [])
        if not documents:
            return None

        doc = documents[0]
        return float(doc["x"]), float(doc["y"])
    except Exception:
        logger.exception("Kakao address search failed")
        return None
