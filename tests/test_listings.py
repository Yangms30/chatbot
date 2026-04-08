"""매물 검색 기본 테스트."""

import pytest

from app.models.schemas import ListingResult


def test_listing_result_model():
    """ListingResult 모델 생성 테스트."""
    listing = ListingResult(
        id="00000000-0000-0000-0000-000000000001",
        address="서울 강남구 역삼동 123-45",
        area_m2=59.5,
        floor=8,
        deposit=50000000,
        monthly_rent=1500000,
        description="역삼역 도보 5분",
    )
    assert listing.address == "서울 강남구 역삼동 123-45"
    assert listing.deposit == 50000000


def test_listing_result_optional_fields():
    """ListingResult 선택 필드 기본값 테스트."""
    listing = ListingResult(
        id="00000000-0000-0000-0000-000000000002",
        address="서울 강남구 삼성동",
    )
    assert listing.area_m2 is None
    assert listing.distance_m is None
