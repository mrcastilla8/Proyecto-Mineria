"""Proveedor del tablero de inicio (HOME-01). No carga artefactos al importar."""
from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from app.core import contracts as c
from app.core.settings import module_path

REQUIRED_FILE = "summary.json"
LIMITATIONS = [
    "Los 31,788,324 registros representan líneas de transacción históricas, no ventas monetarias ni ingresos.",
    "La consola expone métricas y artefactos auditados por cada objetivo; no calcula una puntuación global.",
]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _resolve_summary_path() -> Path | None:
    try:
        base = module_path("home")
    except ValueError:
        return None
    if base is None:
        return None
    target = base / REQUIRED_FILE
    return target if target.is_file() else None


class HomeProvider:
    """Proveedor de resumen agregado del dataset H&M para la portada."""

    def __init__(self) -> None:
        self._cached_key: tuple[str, int, int] | None = None
        self._cached_payload: c.Scientific[c.Summary] | None = None
        self._cached_metadata: c.Metadata | None = None

    def _load(self) -> tuple[c.Scientific[c.Summary], c.Metadata]:
        target = _resolve_summary_path()
        if target is None:
            self._cached_key = None
            self._cached_payload = None
            self._cached_metadata = None
            raise HTTPException(503, "Artefacto de resumen inicial no disponible en HM_ARTIFACT_ROOT")
        stat = target.stat()
        cache_key = (str(target), stat.st_mtime_ns, stat.st_size)
        if self._cached_key == cache_key and self._cached_payload is not None and self._cached_metadata is not None:
            return self._cached_payload, self._cached_metadata

        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
            summary = c.Summary(
                records=int(raw["records"]),
                customers=int(raw["customers"]),
                articles=int(raw["articles"]),
            )
            p_start = date.fromisoformat(raw["period_start"])
            p_end = date.fromisoformat(raw["period_end"])
            if p_end < p_start:
                raise ValueError("period_end anterior a period_start")
        except (ValueError, KeyError, TypeError, json.JSONDecodeError, UnicodeDecodeError, OSError) as exc:
            self._cached_key = None
            self._cached_payload = None
            self._cached_metadata = None
            raise HTTPException(503, "Artefacto de resumen inicial inválido o corrupto") from exc

        metadata = c.Metadata(
            model="Inventario agregado H&M",
            artifact_version=str(raw.get("artifact_version", "home-v1")),
            source=str(raw.get("source", "Resumen agregado de dataset H&M preparado")),
            sha256=_sha256(target),
            unit="registros",
            period_start=p_start,
            period_end=p_end,
            partition="no_aplica",
            sample_size=summary.records,
            limitations=LIMITATIONS,
            provisional=False,
        )
        payload = c.Scientific[c.Summary](data=summary, metadata=metadata)
        self._cached_key = cache_key
        self._cached_payload = payload
        self._cached_metadata = metadata
        return payload, metadata

    def status(self) -> c.ModuleStatus:
        if _resolve_summary_path() is None:
            self._cached_key = None
            self._cached_payload = None
            self._cached_metadata = None
            return c.ModuleStatus(available=False, reason="Artefactos de inicio no configurados en HM_ARTIFACT_ROOT")
        try:
            self._load()
        except HTTPException as exc:
            return c.ModuleStatus(available=False, reason=str(exc.detail))
        return c.ModuleStatus(available=True, reason="Resumen agregado listo")

    def artifacts(self) -> list[c.Metadata]:
        if _resolve_summary_path() is None:
            return []
        try:
            _, metadata = self._load()
        except HTTPException:
            return []
        return [metadata]

    async def invoke(self, operation: str, arguments: dict[str, Any]) -> Any:
        if operation != "resumen":
            raise HTTPException(404, "Operación no soportada en home")
        payload, _ = self._load()
        return payload


provider = HomeProvider()
