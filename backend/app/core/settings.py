"""Rutas privadas configuradas por entorno, nunca embebidas en código."""
import os
from pathlib import Path


def artifact_root() -> Path | None:
    value = os.environ.get("HM_ARTIFACT_ROOT")
    if not value:
        return None
    root = Path(value).expanduser().resolve()
    repository = Path(__file__).resolve().parents[3]
    if root == repository or repository in root.parents:
        raise ValueError("Los recursos privados deben estar fuera del repositorio")
    return root


def module_path(module: str) -> Path | None:
    if module not in {"md1", "md2", "md3", "md4", "home"}:
        raise ValueError("Módulo desconocido")
    root = artifact_root()
    return root / module if root else None
