"""Contrato público v1. Sin algoritmos ni acceso a artefactos privados."""
from datetime import date
from typing import Annotated, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Metadata(Contract):
    model: str
    artifact_version: str
    source: str
    sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    unit: str
    period_start: date | None
    period_end: date | None
    partition: Literal["desarrollo", "entrenamiento", "validacion", "test", "test_retrospectivo", "no_aplica"]
    sample_size: Annotated[int, Field(ge=0)] | None
    limitations: list[str]
    provisional: bool = False


T = TypeVar("T")


class Scientific(Contract, Generic[T]):
    data: T
    metadata: Metadata


class ErrorDetail(Contract):
    code: str
    message: str
    fields: list[str] = []


class ErrorResponse(Contract):
    error: ErrorDetail


class ModuleStatus(Contract):
    available: bool
    reason: str | None = None


class Health(Contract):
    status: Literal["ok"] = "ok"
    contract_version: Literal["1.0.0"] = "1.0.0"
    modules: dict[str, ModuleStatus]


class Manifest(Contract):
    contract_version: Literal["1.0.0"] = "1.0.0"
    artifacts: list[Metadata]


class Summary(Contract):
    records: Annotated[int, Field(ge=0)]
    customers: Annotated[int, Field(ge=0)]
    articles: Annotated[int, Field(ge=0)]


class RFM(Contract):
    recencia_dias: Annotated[float, Field(ge=0)]
    frecuencia_registros: Annotated[int, Field(ge=1)]
    valor_agregado_price: Annotated[float, Field(ge=0)]


class Distance(Contract):
    segment: Literal[0, 1]
    scaled_distance: Annotated[float, Field(ge=0)]


class Segmentation(Contract):
    segment: Literal[0, 1]
    distances: list[Distance]


class Profile(Contract):
    segment: Literal[0, 1]
    count: Annotated[int, Field(ge=0)]
    medians: RFM


class Metric(Contract):
    name: str
    value: float
    metadata: Metadata


class EvaluationDatum(Contract):
    date: date
    value: float


class EvaluationSeries(Contract):
    name: str
    kind: Literal["observado", "pronosticado", "residuo"]
    origin: date | None = None
    points: list[EvaluationDatum]
    metadata: Metadata


class Evaluation(Contract):
    metrics: list[Metric]
    notes: list[str]
    series: list[EvaluationSeries] = Field(default_factory=list)


class Categories(Contract):
    product_type_names: list[str]


class RuleQuery(Contract):
    categories: Annotated[list[Annotated[str, Field(min_length=1, max_length=100)]], Field(min_length=1, max_length=2)]
    sort_by: Literal["confidence", "lift", "support"] = "lift"
    limit: Annotated[int, Field(ge=1, le=5)] = 5

    @model_validator(mode="after")
    def unique(self):
        if len(set(self.categories)) != len(self.categories):
            raise ValueError("Las categorías deben ser distintas")
        return self


class Rule(Contract):
    antecedent: list[str]
    consequent: list[str]
    confidence: Annotated[float, Field(ge=0, le=1)]
    support: Annotated[float, Field(ge=0, le=1)]
    lift: Annotated[float, Field(ge=0)]


class Point(Contract):
    date: date
    value: Annotated[float, Field(ge=0)]


class ForecastQuery(Contract):
    horizon: Literal[7] = 7


ArticleId = Annotated[str, Field(pattern=r"^[0-9]{10}$")]


class Article(Contract):
    article_id: ArticleId
    name: str
    product_type_name: str
    color: str | None
    description: str


class ArticlePage(Contract):
    items: list[Article]
    total: Annotated[int, Field(ge=0)]
    offset: Annotated[int, Field(ge=0)]
    limit: Annotated[int, Field(ge=1, le=50)]


class SimilarQuery(Contract):
    article_id: ArticleId
    top_k: Literal[5] = 5


class Neighbor(Contract):
    article: Article
    cosine: Annotated[float, Field(ge=-1, le=1)]


class Similarity(Contract):
    origin: ArticleId
    neighbors: Annotated[list[Neighbor], Field(max_length=5)]
