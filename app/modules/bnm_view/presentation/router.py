"""GET /api/bnm: the Moldovan banks (BNM DRSB1) from the recorded H4 run and the read-only eba_bnm panel."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from app.core.api import problem_responses
from app.core.api.schemas import Problem
from app.modules.bnm_view.application.ml_explore import MlExplore, build_ml_explore
from app.modules.bnm_view.application.service import BnmView, build_view
from app.modules.bnm_view.domain.model import PERIOD_PATTERN
from app.modules.bnm_view.presentation.ml_schemas import MlExploreResponse
from app.modules.bnm_view.presentation.schemas import (
    BanksResponse,
    PeriodsResponse,
    QuarterResponse,
    SeriesResponse,
    StatusResponse,
)

TAG = "bnm"
Period = Annotated[str, Path(pattern=PERIOD_PATTERN, description="Quarter, e.g. 2015Q1")]


NO_DATA = {404: {"model": Problem, "content": {"application/problem+json": {}},
                 "description": "`bnm-no-data`: the run has no data for the requested quarter (show a plain message); "
                                "`not-found`: unknown bank"}}


def get_view() -> BnmView:
    """Dependency: BnmUnavailable (503 bnm-unavailable) when BNM_DATABASE_URL is not set. Tests override it."""
    return build_view()


def get_ml_explore() -> MlExplore:
    """Dependency: the verified BNM-ML run (503 bnm-unavailable when its files are missing, 409 bnm-ml-integrity on a hash mismatch). Tests override it."""
    return build_ml_explore()


def build_router(guard: list | None = None) -> APIRouter:
    """`guard`: the authentication dependencies of the application (every route needs a logged-in user)."""
    router = APIRouter(prefix="/api/bnm", tags=[TAG], dependencies=guard or [])

    @router.get("/banks", response_model=BanksResponse, operation_id="list_bnm_banks", summary="List the BNM banks and the sector benchmark",
                responses=problem_responses(503))
    def list_banks(view: BnmView = Depends(get_view)):
        return view.banks()

    @router.get("/periods", response_model=PeriodsResponse, operation_id="list_bnm_periods", summary="Quarters present in the run, newest first",
                responses=problem_responses(503))
    def list_periods(view: BnmView = Depends(get_view)):
        return view.periods()

    @router.get("/status", response_model=StatusResponse, operation_id="get_bnm_status", summary="Status of every bank in a quarter",
                responses={**problem_responses(404, 422, 503), **NO_DATA})
    def get_status(profile: Annotated[str, Query(description="legal (BNM regulatory) or npl_eba (sensitivity, non-regulatory)")] = "legal",
                   period: Annotated[str | None, Query(pattern=PERIOD_PATTERN, description="Quarter YYYYQn; default: the latest quarter")] = None,
                   view: BnmView = Depends(get_view)):
        return view.status(profile, period)

    @router.get("/banks/{bank_id}/series", response_model=SeriesResponse, operation_id="get_bnm_bank_series",
                summary="Indicators and status per quarter of one bank", responses=problem_responses(404, 503))
    def get_series(bank_id: str, view: BnmView = Depends(get_view)):
        return view.series(bank_id)

    @router.get("/banks/{bank_id}/quarters/{period}", response_model=QuarterResponse, operation_id="get_bnm_bank_quarter",
                summary="Rules and descriptive checks behind one bank-quarter",
                responses={**problem_responses(404, 422, 503), **NO_DATA})
    def get_quarter(bank_id: str, period: Period, view: BnmView = Depends(get_view)):
        return view.quarter(bank_id, period)

    @router.get("/banks/{bank_id}/ml-explore", response_model=MlExploreResponse, operation_id="get_bnm_bank_ml_explore",
                summary="EXPERIMENTAL: scores of the frozen EU T-7 model for one BNM bank (not validated on Moldova)",
                description="Descriptive, no performance metric, not a probability for Moldova. `band_min`/`band_max` are the lowest and highest score over the primary "
                            "run and the six sensitivity variants. Raw feature values are not exposed. Always show `label` next to the numbers.",
                responses={**problem_responses(404, 409, 503), **NO_DATA})
    def get_ml_explore_bank(bank_id: str, ml: MlExplore = Depends(get_ml_explore)):
        return ml.bank(bank_id)

    return router
