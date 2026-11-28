"""Response models for fund valuation and sector exposure."""

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from app.schemas.types import Sector


class DataQualityIssue(BaseModel):
    code: Literal["missing_price", "zero_market_value", "weights_do_not_sum_to_one"]
    message: str


class PositionValue(BaseModel):
    symbol: str
    sector: Sector
    quantity: Decimal
    price: Decimal
    market_value: Decimal
    weight: Decimal | None


class FundValuation(BaseModel):
    fund_code: str
    as_of_date: date
    currency: str
    market_value: Decimal
    positions: list[PositionValue]
    issues: list[DataQualityIssue]


class SectorExposure(BaseModel):
    sector: Sector
    market_value: Decimal
    weight: Decimal | None


class FundExposure(BaseModel):
    fund_code: str
    as_of_date: date
    currency: str
    market_value: Decimal
    sectors: list[SectorExposure]
    issues: list[DataQualityIssue]
