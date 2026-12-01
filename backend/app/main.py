import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .core.routes import discover, router

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("platform")


@asynccontextmanager
async def lifespan(app):
    discover()
    yield


app = FastAPI(title="H&M Fashion Intelligence", version="1.0.0", lifespan=lifespan)
app.include_router(router)


def error(status, code, message, fields=None):
    return JSONResponse(status_code=status, content={"error": {
        "code": code, "message": message, "fields": fields or []}})


@app.exception_handler(StarletteHTTPException)
async def http_error(request, exc: HTTPException):
    codes = {404: "not_found", 422: "invalid_input", 503: "module_unavailable"}
    return error(exc.status_code, codes.get(exc.status_code, "http_error"), str(exc.detail))


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    return error(422, "invalid_input", "Revise los campos de entrada",
                 [".".join(map(str, e["loc"])) for e in exc.errors()])


@app.exception_handler(Exception)
async def internal_error(request, exc):
    logger.error("Fallo interno: %s", type(exc).__name__)
    return error(500, "internal_error", "No se pudo completar la operación")


@app.middleware("http")
async def timing(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    response.headers["Server-Timing"] = f"app;dur={(time.perf_counter()-start)*1000:.2f}"
    # No registrar query, cuerpo, IDs ni rutas privadas.
    logger.info("HTTP %s %s", request.method, response.status_code)
    return response
