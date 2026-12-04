"""Proveedor MD1 descubierto por la API v1."""

from threading import Lock
from zipfile import BadZipFile

from fastapi import HTTPException

from ...core import contracts as c
from ...core.settings import module_path
from .bundle import PACKAGE, Bundle, read_bundle


class MD1Provider:
    def __init__(self):
        self._lock = Lock()
        self._signature = None
        self._bundle: Bundle | None = None

    def _load(self) -> Bundle | None:
        try:
            directory = module_path("md1")
            if directory is None:
                return None
            path = directory / PACKAGE
            stat = path.stat()
        except (OSError, ValueError):
            return None
        signature = (path, stat.st_ino, stat.st_mtime_ns, stat.st_size)
        with self._lock:
            if signature != self._signature:
                try:
                    self._bundle = read_bundle(path)
                except (OSError, BadZipFile, ValueError, KeyError, TypeError, SyntaxError):
                    self._bundle = None
                self._signature = signature
            return self._bundle

    def status(self) -> c.ModuleStatus:
        if self._load() is None:
            return c.ModuleStatus(available=False, reason="Paquete verificado de MD1 ausente o inválido")
        return c.ModuleStatus(available=True)

    def artifacts(self) -> list[c.Metadata]:
        bundle = self._load()
        return list(bundle.artifacts) if bundle else []

    async def invoke(self, operation: str, arguments: dict):
        bundle = self._load()
        if bundle is None:
            raise HTTPException(503, "Paquete verificado de MD1 no disponible")
        match operation:
            case "segmentar":
                rfm = c.RFM.model_validate(arguments)
                return c.Scientific[c.Segmentation](data=bundle.model.classify(rfm), metadata=bundle.model_metadata)
            case "perfiles":
                return bundle.profiles
            case "evaluacion":
                return bundle.evaluation
            case _:
                raise HTTPException(404, "Operación MD1 desconocida")


provider = MD1Provider()
