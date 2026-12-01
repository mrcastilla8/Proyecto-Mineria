"""Lector y escritor seguro de arreglos .npy sin deserialización Pickle.

Usa NumPy (con mmap_mode='r' cuando está disponible) y ofrece un respaldo
en biblioteca estándar de Python para mantener compatibilidad con el entorno
mínimo de plataforma mientras se coordina la dependencia científica.
"""

from __future__ import annotations

import array
import ast
import importlib.util
import struct
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

HAS_NUMPY = importlib.util.find_spec("numpy") is not None

_DTYPE_TO_ARRAY: dict[str, tuple[str, int]] = {
    "<f4": ("f", 4),
    "|f4": ("f", 4),
    "<f8": ("d", 8),
    "|f8": ("d", 8),
    "<i4": ("i", 4),
    "|i4": ("i", 4),
    "<i8": ("q", 8),
    "|i8": ("q", 8),
    "<u4": ("I", 4),
    "|u4": ("I", 4),
    "<u8": ("Q", 8),
    "|u8": ("Q", 8),
}


class SimpleNpyArray:
    """Representación compacta de un arreglo NPY 1D o 2D en memoria."""

    def __init__(self, shape: tuple[int, ...], descr: str, flat: array.array) -> None:
        self.shape = shape
        self.ndim = len(shape)
        self.descr = descr
        self.flat = flat
        self.kind = descr.lstrip("<>=|")[0]

    def __len__(self) -> int:
        return self.shape[0] if self.shape else 0

    def __getitem__(self, index: int) -> Any:
        if self.ndim == 1:
            return self.flat[index]
        if self.ndim == 2:
            cols = self.shape[1]
            start = index * cols
            return self.flat[start : start + cols]
        raise IndexError("Solo se admiten arreglos 1D o 2D")

    def tolist(self) -> list[Any]:
        if self.ndim == 1:
            return list(self.flat)
        if self.ndim == 2:
            cols = self.shape[1]
            return [list(self.flat[r * cols : (r + 1) * cols]) for r in range(self.shape[0])]
        return list(self.flat)


def _read_npy_header(path: Path) -> tuple[str, bool, tuple[int, ...], int]:
    with path.open("rb") as fh:
        magic = fh.read(6)
        if magic != b"\x93NUMPY":
            raise ValueError("Cabecera NPY inválida")
        version = fh.read(2)
        if len(version) != 2:
            raise ValueError("Versión NPY incompleta")
        major, _minor = version[0], version[1]
        if major == 1:
            header_len_bytes = fh.read(2)
            if len(header_len_bytes) != 2:
                raise ValueError("Longitud de cabecera NPY v1 incompleta")
            (header_len,) = struct.unpack("<H", header_len_bytes)
        elif major in (2, 3):
            header_len_bytes = fh.read(4)
            if len(header_len_bytes) != 4:
                raise ValueError("Longitud de cabecera NPY v2/v3 incompleta")
            (header_len,) = struct.unpack("<I", header_len_bytes)
        else:
            raise ValueError(f"Versión NPY no soportada: {major}")

        raw_header = fh.read(header_len)
        if len(raw_header) != header_len:
            raise ValueError("Cabecera NPY truncada")
        data_offset = fh.tell()

    encoding = "utf-8" if major >= 3 else "latin1"
    header = ast.literal_eval(raw_header.decode(encoding).strip())
    if not isinstance(header, dict):
        raise ValueError("Metadatos NPY inválidos")
    descr = header.get("descr")
    fortran_order = header.get("fortran_order")
    shape = header.get("shape")
    if not isinstance(descr, str) or not isinstance(fortran_order, bool) or not isinstance(shape, tuple):
        raise ValueError("Campos obligatorios de cabecera NPY inválidos")
    if not all(isinstance(dim, int) and dim >= 0 for dim in shape):
        raise ValueError("Dimensiones NPY inválidas")
    return descr, fortran_order, shape, data_offset


def load_npy(path: Path) -> Any:
    """Carga un archivo .npy de forma segura (allow_pickle=False)."""
    descr, fortran_order, shape, data_offset = _read_npy_header(path)
    if fortran_order and len(shape) > 1 and min(shape) > 1:
        raise ValueError("No se admite orden Fortran para matrices MD4; se requiere C-order")

    kind = descr.lstrip("<>=|")[0] if len(descr) >= 2 else ""
    if kind not in ("f", "i", "u"):
        raise ValueError("Solo se admiten tipos numéricos (float/int/uint) sin Pickle")

    if HAS_NUMPY:
        import numpy as np  # type: ignore[import-not-found]

        arr = np.load(path, allow_pickle=False, mmap_mode="r")
        if arr.dtype.kind not in ("f", "i", "u"):
            raise ValueError("El archivo .npy contiene un tipo no numérico")
        return arr

    if descr not in _DTYPE_TO_ARRAY:
        raise ValueError(f"Dtype NPY no soportado en modo estándar: {descr}")
    typecode, itemsize = _DTYPE_TO_ARRAY[descr]

    expected_count = 1
    for dim in shape:
        expected_count *= dim
    expected_bytes = expected_count * itemsize
    actual_size = path.stat().st_size - data_offset
    if actual_size != expected_bytes:
        raise ValueError("Tamaño de payload .npy inconsistente con su cabecera")

    buf = array.array(typecode)
    if buf.itemsize != itemsize:
        raise ValueError(f"Tamaño de tipo incompatible en plataforma para {descr}")
    with path.open("rb") as fh:
        fh.seek(data_offset)
        buf.fromfile(fh, expected_count)
    if sys.byteorder != "little" and descr.startswith("<"):
        buf.byteswap()
    return SimpleNpyArray(shape=shape, descr=descr, flat=buf)


def _write_npy(path: Path, descr: str, shape: tuple[int, ...], payload: bytes) -> None:
    header_str = f"{{'descr': '{descr}', 'fortran_order': False, 'shape': {shape!r}, }}"
    header_bytes = header_str.encode("latin1")
    prefix_len = 10  # magic (6) + version (2) + uint16 header_len (2)
    total_len = prefix_len + len(header_bytes) + 1  # +1 for trailing newline
    pad_len = (64 - (total_len % 64)) % 64
    padded_header = header_bytes + (b" " * pad_len) + b"\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as fh:
        fh.write(b"\x93NUMPY\x01\x00")
        fh.write(struct.pack("<H", len(padded_header)))
        fh.write(padded_header)
        fh.write(payload)


def save_npy_f32(path: Path, rows: Sequence[Sequence[float]]) -> None:
    """Serializa una matriz 2D float32 en formato .npy estándar."""
    n_rows = len(rows)
    n_cols = len(rows[0]) if n_rows > 0 else 0
    buf = array.array("f")
    for row in rows:
        if len(row) != n_cols:
            raise ValueError("Todas las filas deben tener la misma dimensión")
        buf.extend(float(v) for v in row)
    if sys.byteorder != "little":
        buf.byteswap()
    _write_npy(path, "<f4", (n_rows, n_cols), buf.tobytes())


def save_npy_i32(path: Path, values: Sequence[int]) -> None:
    """Serializa un vector 1D int32 en formato .npy estándar."""
    buf = array.array("i", (int(v) for v in values))
    if sys.byteorder != "little":
        buf.byteswap()
    _write_npy(path, "<i4", (len(values),), buf.tobytes())
