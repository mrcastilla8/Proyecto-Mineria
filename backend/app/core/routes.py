"""Registro contractual; delegación opcional sin implementaciones científicas."""
from datetime import date
from importlib import import_module
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from starlette.concurrency import run_in_threadpool

from . import contracts as c
from .provider import Provider

router = APIRouter(prefix="/api/v1")
providers: dict[str, Provider] = {}
dependency_failures: set[str] = set()


def discover():
    providers.clear()
    dependency_failures.clear()
    for name in ("md1", "md2", "md3", "md4", "home"):
        path = f"app.modules.{name}.provider"
        try:
            providers[name] = import_module(path).provider
        except ModuleNotFoundError as exc:
            if exc.name not in ("app.modules", f"app.modules.{name}", path):
                dependency_failures.add(name)


def statuses():
    return {name: providers[name].status() if name in providers else c.ModuleStatus(
        available=False, reason="Dependencia del módulo no instalada" if name in dependency_failures
        else "Entrega del módulo pendiente") for name in ("md1", "md2", "md3", "md4")}


async def invoke(module, operation, arguments=None):
    provider = providers.get(module)
    if provider is None:
        raise HTTPException(503, "Módulo no disponible")
    status = await run_in_threadpool(provider.status)
    if not status.available:
        raise HTTPException(503, "Módulo no disponible")
    return await provider.invoke(operation, arguments or {})


@router.get("/health", response_model=c.Health)
def health():
    return c.Health(modules=statuses())


@router.get("/manifest", response_model=c.Manifest)
def manifest():
    return c.Manifest(artifacts=[a for p in providers.values() for a in p.artifacts()])


@router.get("/dashboard/resumen", response_model=c.Scientific[c.Summary])
async def summary():
    return await invoke("home", "resumen")


@router.post("/md1/segmentar", response_model=c.Scientific[c.Segmentation])
async def segment(body: c.RFM):
    return await invoke("md1", "segmentar", body.model_dump())


@router.get("/md1/perfiles", response_model=c.Scientific[list[c.Profile]])
async def profiles():
    return await invoke("md1", "perfiles")


@router.get("/md2/categorias", response_model=c.Scientific[c.Categories])
async def categories(q: Annotated[str, Query(max_length=100)] = ""):
    return await invoke("md2", "categorias", {"q": q})


@router.post("/md2/reglas/buscar", response_model=c.Scientific[list[c.Rule]])
async def rules(body: c.RuleQuery):
    return await invoke("md2", "reglas", body.model_dump())


@router.get("/md3/serie", response_model=c.Scientific[list[c.Point]])
async def series(start: date | None = None, end: date | None = None):
    if start and end and (end < start or (end - start).days > 730):
        raise HTTPException(422, "Rango visual inválido: máximo 730 días")
    if (start and start > date(2020, 6, 3)) or (end and end > date(2020, 6, 3)):
        raise HTTPException(422, "El histórico admisible termina el 2020-06-03")
    return await invoke("md3", "serie", {"start": start, "end": end})


@router.post("/md3/pronosticar", response_model=c.Scientific[list[c.Point]])
async def forecast(body: c.ForecastQuery):
    return await invoke("md3", "pronosticar", body.model_dump())


@router.get("/md4/articulos", response_model=c.Scientific[c.ArticlePage])
async def articles(q: Annotated[str, Query(max_length=100)] = "",
                   product_type_name: Annotated[str | None, Query(max_length=100)] = None,
                   offset: Annotated[int, Query(ge=0)] = 0,
                   limit: Annotated[int, Query(ge=1, le=50)] = 20):
    return await invoke("md4", "articulos", {"q": q, "product_type_name": product_type_name,
                                            "offset": offset, "limit": limit})


@router.post("/md4/similares", response_model=c.Scientific[c.Similarity])
async def similar(body: c.SimilarQuery):
    return await invoke("md4", "similares", body.model_dump())


def evaluation_endpoint(module):
    async def endpoint():
        return await invoke(module, "evaluacion")
    return endpoint


for module in ("md1", "md2", "md3", "md4"):
    router.add_api_route(f"/{module}/evaluacion", evaluation_endpoint(module),
                         methods=["GET"], response_model=c.Scientific[c.Evaluation],
                         operation_id=f"{module}_evaluacion")


for route in router.routes:
    for status in (404, 422, 503, 500):
        route.responses[status] = {"model": c.ErrorResponse, "description": "Error contractual"}
