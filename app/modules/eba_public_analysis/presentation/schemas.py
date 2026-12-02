from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    """Response models whose shape is fixed by the code: an extra or misspelt field fails validation."""
    model_config = ConfigDict(extra="forbid")


class PublicPeriod(BaseModel):
    version_id: int
    year: int
    quarter: int
    period_end: str
    import_id: int
    rows_oth: int
    rows_cre: int
    rows_mrk: int
    rows_sov: int


class Preview(BaseModel):
    version_id: int
    dataset: str
    columns: list[str]
    rows: list[dict[str, Any]]
    total: int
    page: int
    page_size: int
    pages: int


class PublicProfileColumn(Strict):
    name: str = Field(description="Column of the public view")
    nulls: int = Field(description="Rows of the version where the column is NULL")
    distinct: int = Field(description="Distinct non-NULL values of the column in the version")


class PublicAmountStats(Strict):
    """Statistics of `amount`; all null when the selection is empty or every amount is NULL."""
    min: float | None
    max: float | None
    mean: float | None


class Profile(Strict):
    version_id: int
    dataset: str
    rows: int
    columns: list[PublicProfileColumn]
    amount: PublicAmountStats


class PublicHistogramBin(Strict):
    x0: float = Field(description="Lower edge of the bin")
    x1: float = Field(description="Upper edge of the bin (equal-width bins from min to max)")
    count: int


class Histogram(Strict):
    version_id: int
    dataset: str
    item: str
    period: str
    rows: int = Field(description="Rows of the item and period")
    bins: list[PublicHistogramBin] = Field(description="Empty when there are no rows or every amount is the same")
    stats: PublicAmountStats


class Aggregate(BaseModel):
    version_id: int
    dataset: str
    item: str
    period: str
    function: str
    value: float | int | None


class PublicScatterPoint(Strict):
    lei_code: str
    x: float | None = Field(description="Amount of item_x (NULL when the source amount is empty)")
    y: float | None = Field(description="Amount of item_y (NULL when the source amount is empty)")


class Scatter(Strict):
    version_id: int
    dataset: str
    item_x: str
    item_y: str
    period: str
    points: list[PublicScatterPoint]


class ReportType(BaseModel):
    name: str
    label: str
    datasets: list[str]


class ReportYear(BaseModel):
    year: int


class ReportQuarter(BaseModel):
    period: str
    quarter: str
    reporting_date: str


class BankSummary(BaseModel):
    bank_id: int
    lei: str
    name: str | None
    country: str | None
    first_period: str | None
    last_period: str | None
    periods: int
    specialist_institution: bool


class BankList(BaseModel):
    rows: list[BankSummary]
    total: int
    page: int
    page_size: int


class PanelSeries(BaseModel):
    bank_id: int
    periods: list[dict[str, Any]]


class CrossSection(BaseModel):
    period: str
    feature: str
    values: list[dict[str, Any]]


class FeatureDefinition(BaseModel):
    name: str
    label: str
    formula: str
    unit: str
    first_period: str
    risk_direction: str


class PanelFeatures(BaseModel):
    features: list[FeatureDefinition]
    flags: dict[str, str]


class IndicatorSeries(BaseModel):
    indicator_id: int
    bank_id: int
    rows: list[dict[str, Any]]
