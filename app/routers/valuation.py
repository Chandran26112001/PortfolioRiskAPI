"""Endpoints for fund valuation and sector exposure."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from app.dependencies import FundRepoDep, ValuationRepoDep
from app.schemas.errors import NOT_FOUND, VALIDATION_ERROR
from app.schemas.types import FundCode
from app.schemas.valuation import FundExposure, FundValuation
from app.services.valuation import sector_exposure, value_fund

router = APIRouter(
    prefix="/funds/{code}", tags=["valuation"], responses=NOT_FOUND | VALIDATION_ERROR
)

AsOfDate = Annotated[date, Query(description="Valuation date.", examples=["2026-11-27"])]


@router.get("/valuation", summary="Market value and weight of each position")
def get_valuation(
    code: FundCode, as_of: AsOfDate, funds: FundRepoDep, valuations: ValuationRepoDep
) -> FundValuation:
    return value_fund(valuations, funds.get_by_code(code), as_of)


@router.get("/exposure", summary="Market value and weight per sector")
def get_exposure(
    code: FundCode, as_of: AsOfDate, funds: FundRepoDep, valuations: ValuationRepoDep
) -> FundExposure:
    return sector_exposure(valuations, funds.get_by_code(code), as_of)
