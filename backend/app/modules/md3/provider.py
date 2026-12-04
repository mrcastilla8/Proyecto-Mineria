"""Adaptador contractual del módulo MD3 para el registro central de FastAPI."""
from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from app.core import contracts as c
from app.modules.md3.artifacts import Md3ArtifactStore
from app.modules.md3.service import get_evaluation, get_forecast, get_series


class Md3Provider:
    """Implementa el protocolo Provider sin cargar modelos al importar."""

    def __init__(self) -> None:
        self._store = Md3ArtifactStore()

    def status(self) -> c.ModuleStatus:
        return self._store.check_availability()

    def artifacts(self) -> list[c.Metadata]:
        return self._store.public_artifacts()

    async def invoke(self, operation: str, arguments: dict[str, Any]) -> Any:
        try:
            bundle = self._store.load()
        except FileNotFoundError as exc:
            raise HTTPException(503, "Artefactos MD3 no disponibles") from exc

        if operation == "serie":
            return get_series(bundle, arguments.get("start"), arguments.get("end"))
        if operation == "pronosticar":
            return get_forecast(bundle, int(arguments.get("horizon", 7)))
        if operation == "evaluacion":
            return get_evaluation(bundle)
        raise HTTPException(404, "Operación MD3 no reconocida")


provider = Md3Provider()
