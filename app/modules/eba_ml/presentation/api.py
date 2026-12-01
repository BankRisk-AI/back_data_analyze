from __future__ import annotations  # noqa: I001

from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from app.core.api import problem_responses
from app.modules.auth.public import AuthUser, audited, require_admin, require_user
from app.modules.eba_ml.application import service
from app.core.exceptions import InvalidParameter
from app.modules.eba_ml.application import bank_scores
from app.modules.eba_ml.presentation.bank_schemas import BankHistory, BankScores

TAG = "ml"
PageParam = Annotated[int, Query(ge=1)]
SizeParam = Annotated[int, Query(ge=1, le=200)]


# ---------------------------------------------------------------------------
# Response schemas
# ---------------------------------------------------------------------------

class MLOptions(BaseModel):
    grids: list[str]
    feature_sets: list[str]
    algorithms: list[str]
    thresholds: list[str]
    max_budget: int
    folds: list[int]
    labels: list[str]
    tail_quantiles: list[float]
    top_alert_share: float


class DatasetRow(BaseModel):
    model_config = ConfigDict(extra="allow")
    dataset_id: int
    target: str
    grid: str
    feature_set: str
    status: str


class ExperimentRow(BaseModel):
    model_config = ConfigDict(extra="allow")
    experiment_id: int
    dataset_id: int
    status: str


class ModelRow(BaseModel):
    model_config = ConfigDict(extra="allow")
    model_id: int
    experiment_id: int
    algorithm: str
    status: str
    protected: bool


class PredictionRow(BaseModel):
    model_config = ConfigDict(extra="allow")
    model_id: int
    bank_id: str
    period_end: Any
    threshold_setting: str
    probability: float
    alert: bool


class PagedDatasets(BaseModel):
    items: list[DatasetRow]
    page: int
    page_size: int
    total: int


class PagedExperiments(BaseModel):
    items: list[ExperimentRow]
    page: int
    page_size: int
    total: int


class PagedModels(BaseModel):
    items: list[ModelRow]
    page: int
    page_size: int
    total: int


class PagedPredictions(BaseModel):
    items: list[PredictionRow]
    page: int
    page_size: int


class DatasetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target: str
    grid: str
    feature_set: str = "robustness_v1"
    content_hash: str = "0" * 64


class ExperimentRequest(DatasetRequest):
    label: str = "E2_or_E3"
    tail_quantile: float | None = None
    algorithms: list[str] = Field(default_factory=lambda: ["XGB"])
    seed: int = 20261121
    folds: list[int] = Field(default_factory=lambda: [2017, 2018, 2019, 2020, 2021])
    budget: int = Field(default=60, ge=1, le=60)
    thresholds: list[str] = Field(default_factory=lambda: ["operating_point_f2"])


class DeleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model_name: str


def build_router(schema: str | None = None):
    router = APIRouter(prefix="/api/ml", tags=[TAG], dependencies=[Depends(require_user)])

    @router.get("/options", operation_id="get_ml_options", summary="ML options",
                response_model=MLOptions)
    def options(): return service.options()

    @router.get("/datasets", operation_id="list_ml_datasets", summary="List ML datasets",
                response_model=PagedDatasets)
    def datasets(page: PageParam = 1, page_size: SizeParam = 50):
        return service.list_rows("ml_dataset", page, page_size)

    @router.post("/datasets", operation_id="create_ml_dataset", summary="Create ML dataset",
                 responses=problem_responses(401, 403, 422), dependencies=[Depends(require_admin)])
    def create_dataset(payload: DatasetRequest, request: Request, admin: AuthUser = Depends(require_admin)):
        with audited(request, admin, "ml.create_dataset", "ml_dataset") as box:
            out = service.create_dataset(payload.model_dump())
            box.entity_id = out.get("dataset_id")
            return out

    @router.get("/datasets/{dataset_id}", operation_id="get_ml_dataset", summary="Get ML dataset",
                 response_model=DatasetRow, responses=problem_responses(404))
    def dataset(dataset_id: int): return service.get_row("ml_dataset", "dataset_id", dataset_id)

    @router.get("/experiments", operation_id="list_ml_experiments", summary="List ML experiments",
                response_model=PagedExperiments)
    def experiments(page: PageParam = 1, page_size: SizeParam = 50):
        return service.list_rows("ml_experiment", page, page_size)

    @router.post("/experiments", operation_id="create_ml_experiment", summary="Create ML experiment",
                 responses=problem_responses(401, 403, 409, 422), dependencies=[Depends(require_admin)])
    def create_experiment(payload: ExperimentRequest, request: Request, admin: AuthUser = Depends(require_admin)):
        """Enqueues the training job (one at a time; 409 `training-in-progress` otherwise). The model it produces is a candidate,
        never the champion: promotion is a separate admin action."""
        with audited(request, admin, "ml.train", "ml_experiment") as box:
            out = service.create_experiment(payload.model_dump(), created_by=admin.id)
            box.entity_id = out.get("experiment_id")
            box.detail["job_id"] = out.get("job_id")
            return out

    @router.get("/experiments/{experiment_id}", operation_id="get_ml_experiment", summary="Get ML experiment",
                 response_model=ExperimentRow, responses=problem_responses(404))
    def experiment(experiment_id: int): return service.get_row("ml_experiment", "experiment_id", experiment_id)

    @router.post("/experiments/{experiment_id}/cancel", operation_id="cancel_ml_experiment", summary="Cancel ML experiment",
                 responses=problem_responses(401, 403, 404, 400), dependencies=[Depends(require_admin)])
    def cancel(experiment_id: int, request: Request, admin: AuthUser = Depends(require_admin)):
        with audited(request, admin, "ml.cancel_experiment", "ml_experiment", experiment_id):
            return service.cancel_experiment(experiment_id)

    @router.get("/models", operation_id="list_ml_models", summary="List ML models",
                response_model=PagedModels)
    def models(page: PageParam = 1, page_size: SizeParam = 50, status: str | None = None):
        where = "WHERE status=%s" if status else ""
        return service.list_rows("ml_model", page, page_size, where, (status,) if status else ())

    @router.post("/models/compare", operation_id="compare_ml_models", summary="Compare ML models")
    def compare(model_ids: list[int] = Body(..., embed=True)):
        if not 2 <= len(model_ids) <= 4:
            raise InvalidParameter("compare requires 2 to 4 models")  # noqa: I001
        return {"models": [service.get_row("ml_model", "model_id", value) for value in model_ids]}

    @router.get("/models/{model_id}", operation_id="get_ml_model", summary="Get ML model",
                 response_model=ModelRow, responses=problem_responses(404))
    def model(model_id: int): return service.get_row("ml_model", "model_id", model_id)

    @router.post("/models/{model_id}/champion", operation_id="promote_ml_model", summary="Promote ML champion",
                 responses=problem_responses(401, 403, 404, 400), dependencies=[Depends(require_admin)])
    def champion(model_id: int, request: Request, admin: AuthUser = Depends(require_admin)):
        with audited(request, admin, "ml.promote_model", "ml_model", model_id):
            return service.promote_model(model_id)

    @router.post("/models/{model_id}/archive", operation_id="archive_ml_model", summary="Archive ML model",
                 responses=problem_responses(401, 403, 404, 409, 422), dependencies=[Depends(require_admin)])
    def archive(model_id: int, request: Request, admin: AuthUser = Depends(require_admin),
                confirm: int = Query(..., description="Must equal the model id: exact confirmation")):
        if confirm != model_id:
            raise InvalidParameter("confirm must equal the model id")
        with audited(request, admin, "ml.archive_model", "ml_model", model_id):
            return service.archive_model(model_id)

    @router.delete("/models/{model_id}", operation_id="delete_ml_model", summary="Delete ML model",
                   responses=problem_responses(401, 403, 404, 409, 422), dependencies=[Depends(require_admin)])
    def delete(model_id: int, payload: DeleteRequest, request: Request, admin: AuthUser = Depends(require_admin)):
        """Admin only; the exact model name is the confirmation; protected and champion models are refused; audited."""
        with audited(request, admin, "ml.delete_model", "ml_model", model_id):
            service.hard_delete_model(model_id, payload.model_name)
            return {"model_id": model_id, "status": "deleted"}

    @router.get("/predictions", operation_id="list_ml_predictions", summary="List ML predictions",
                response_model=PagedPredictions)
    def predictions(page: PageParam = 1, page_size: SizeParam = 50,
                    champion_only: bool = True, threshold_setting: str | None = None):
        return service.list_predictions(page, page_size, champion_only, threshold_setting)

    @router.get("/banks/{bank_id}/scores", operation_id="get_ml_bank_scores", summary="ML scores of one bank",
                response_model=BankScores, responses=problem_responses(401, 404, 422))
    def bank_scores_route(bank_id: int, period: Annotated[str | None, Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$", description="YYYY-MM; default: the latest period "
                          "in which the bank has a score (else the latest scored period)")] = None):
        """Read only. One entry per champion and evaluation model: score, rank among the banks scored by that model in the period, alerts per
        threshold setting and the stored top-5 contributions. `no_score_reason` explains a bank without a score."""
        return bank_scores.bank_scores(bank_id, period)

    @router.get("/banks/{bank_id}/history", operation_id="get_ml_bank_history", summary="ML score history of one bank",
                response_model=BankHistory, responses=problem_responses(401, 404, 422))
    def bank_history_route(bank_id: int, model_id: Annotated[int | None, Query(ge=1, description="default: the champion")] = None):
        """Read only. Score, rank, n_scored and alert per threshold setting for every scored period of the bank (oldest first)."""
        return bank_scores.bank_history(bank_id, model_id)

    return router
