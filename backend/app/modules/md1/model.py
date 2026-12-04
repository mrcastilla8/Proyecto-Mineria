"""Inferencia con los centros y la transformación exportados por MD1."""

from ast import literal_eval
from dataclasses import dataclass
from io import BytesIO
from math import dist, isfinite, log1p, prod
from struct import unpack
from zipfile import ZipFile

from ...core.contracts import RFM, Distance, Segmentation

FEATURES = ("recencia_dias", "frecuencia_registros", "valor_agregado_price")


def _float_array(archive: ZipFile, name: str, shape: tuple[int, ...]) -> tuple[float, ...]:
    entry = archive.getinfo(f"{name}.npy")
    if entry.file_size > 1024:
        raise ValueError("Matriz NPY fuera del tamaño del modelo MD1")
    raw = archive.read(entry)
    if len(raw) < 10 or raw[:8] != b"\x93NUMPY\x01\x00":
        raise ValueError("Formato NPY inesperado")
    header_end = 10 + int.from_bytes(raw[8:10], "little")
    header = literal_eval(raw[10:header_end].decode("ascii").strip())
    if header != {"descr": "<f8", "fortran_order": False, "shape": shape}:
        raise ValueError("Tipo u orden de matriz incompatible")
    if len(raw) - header_end != prod(shape) * 8:
        raise ValueError("Longitud de matriz incompatible")
    values = unpack(f"<{prod(shape)}d", raw[header_end:])
    if not all(map(isfinite, values)):
        raise ValueError("El modelo contiene valores no finitos")
    return values


@dataclass(frozen=True)
class FrozenModel:
    centers: tuple[tuple[float, ...], tuple[float, ...]]
    median: tuple[float, ...]
    scale: tuple[float, ...]

    @classmethod
    def from_npz(cls, raw: bytes) -> "FrozenModel":
        with ZipFile(BytesIO(raw)) as archive:
            names = archive.namelist()
            if len(names) != 5 or set(names) != {
                "centers.npy", "median.npy", "scale.npy", "cap.npy", "medoid_rows.npy",
            }:
                raise ValueError("Campos NPZ incompatibles con la exportación MD1")
            centers = _float_array(archive, "centers", (2, 3))
            median = _float_array(archive, "median", (3,))
            scale = _float_array(archive, "scale", (3,))
            _float_array(archive, "cap", (0,))
        if any(value <= 0 for value in scale):
            raise ValueError("Escala MD1 inválida")
        return cls((centers[:3], centers[3:]), median, scale)

    def transform(self, rfm: RFM) -> tuple[float, ...]:
        transformed = (
            rfm.recencia_dias,
            log1p(rfm.frecuencia_registros),
            log1p(rfm.valor_agregado_price),
        )
        return tuple(
            (value - median) / scale
            for value, median, scale in zip(transformed, self.median, self.scale, strict=True)
        )

    def classify(self, rfm: RFM) -> Segmentation:
        scaled = self.transform(rfm)
        distance_zero, distance_one = (dist(scaled, center) for center in self.centers)
        return Segmentation(
            segment=0 if distance_zero <= distance_one else 1,
            distances=[
                Distance(segment=0, scaled_distance=distance_zero),
                Distance(segment=1, scaled_distance=distance_one),
            ],
        )
