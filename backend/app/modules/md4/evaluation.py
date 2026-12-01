"""Carga y validación de evidencias automáticas de evaluación MD4."""

from __future__ import annotations

import csv
import json
import math
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from app.core import contracts as c

from .artifacts import (
    EVAL_CSV_FILENAME,
    EVAL_DICT_FILENAME,
    MD4ArtifactCorruptedError,
)


@dataclass(slots=True, frozen=True)
class MD4EvaluationData:
    evaluation: c.Evaluation
    metadata: c.Metadata


def _parse_finite_float(raw: Any, label: str) -> float:
    text = str(raw).strip()
    if not text:
        raise MD4ArtifactCorruptedError(f"Valor vacío para métrica {label}")
    if "/" in text:
        parts = text.split("/", maxsplit=1)
        if len(parts) == 2:
            num = float(parts[0].strip())
            den = float(parts[1].strip())
            if not (math.isfinite(num) and math.isfinite(den)) or den <= 0:
                raise MD4ArtifactCorruptedError(f"Fracción inválida para métrica {label}")
            return num / den
    try:
        value = float(text.replace(",", "."))
    except ValueError as exc:
        raise MD4ArtifactCorruptedError(f"Valor numérico inválido en {label}") from exc
    if not math.isfinite(value):
        raise MD4ArtifactCorruptedError(f"Valor no finito detectado en {label}")
    return value


def _parse_optional_int(raw: Any) -> int | None:
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    try:
        value = int(text)
    except ValueError:
        return None
    return value if value >= 0 else None


def _parse_optional_date(raw: Any) -> date | None:
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    return date.fromisoformat(text)


def _normalize_partition(raw: Any) -> str:
    allowed = {
        "desarrollo",
        "entrenamiento",
        "validacion",
        "test",
        "test_retrospectivo",
        "no_aplica",
    }
    text = str(raw or "validacion").strip().lower()
    return text if text in allowed else "validacion"


def load_md4_evaluation(
    *,
    eval_csv_path: Path,
    eval_dict_path: Path,
    eval_csv_sha256: str,
    artifact_version: str,
) -> MD4EvaluationData:
    """Construye c.Evaluation exclusivamente desde evidencias verificadas en disco."""
    try:
        dict_payload = json.loads(eval_dict_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise MD4ArtifactCorruptedError("No se pudo leer md4_diccionario_metricas.json") from exc

    if not isinstance(dict_payload, dict):
        raise MD4ArtifactCorruptedError("md4_diccionario_metricas.json debe ser un objeto JSON")

    metric_defs = dict_payload.get("metrics", dict_payload)
    if not isinstance(metric_defs, dict):
        metric_defs = {}

    default_partition = _normalize_partition(dict_payload.get("partition", "validacion"))
    default_sample_size = _parse_optional_int(dict_payload.get("sample_size"))
    default_period_start = _parse_optional_date(dict_payload.get("period_start"))
    default_period_end = _parse_optional_date(dict_payload.get("period_end"))
    default_limitations = dict_payload.get("limitations")
    if not isinstance(default_limitations, list) or not all(isinstance(x, str) for x in default_limitations):
        default_limitations = [
            "Evaluación automática estructural sobre catálogo; no mide preferencia humana ni eficacia comercial.",
            "Sin evaluación humana PPS/Kappa; TF-IDF y LSA figuran solo como comparadores históricos de evaluación.",
        ]

    try:
        with eval_csv_path.open("r", encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            fieldnames = list(reader.fieldnames or [])
            rows = list(reader)
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        raise MD4ArtifactCorruptedError("No se pudo leer md4_comparacion_topk_modelos.csv") from exc

    if not rows or not fieldnames:
        raise MD4ArtifactCorruptedError("El CSV de evaluación MD4 está vacío")

    lowered = {f.strip().lower(): f for f in fieldnames}
    col_model = lowered.get("model") or lowered.get("modelo")
    if not col_model:
        raise MD4ArtifactCorruptedError("Falta columna model/modelo en md4_comparacion_topk_modelos.csv")

    col_metric = lowered.get("metric") or lowered.get("metrica")
    col_value = lowered.get("value") or lowered.get("valor")
    metrics: list[c.Metric] = []

    if col_metric and col_value:
        col_unit = lowered.get("unit") or lowered.get("unidad")
        col_part = lowered.get("partition") or lowered.get("particion")
        col_n = lowered.get("sample_size") or lowered.get("n")
        for row in rows:
            model_name = (row.get(col_model) or "").strip()
            metric_name = (row.get(col_metric) or "").strip()
            if not model_name or not metric_name:
                raise MD4ArtifactCorruptedError("Fila de evaluación sin modelo o métrica")
            val = _parse_finite_float(row.get(col_value), f"{model_name}:{metric_name}")
            meta_def = metric_defs.get(metric_name, {})
            if not isinstance(meta_def, dict):
                meta_def = {}
            unit = (
                (row.get(col_unit) or "").strip() if col_unit else ""
            ) or str(meta_def.get("unit") or "proporción")
            partition = _normalize_partition(
                (row.get(col_part) if col_part else None) or meta_def.get("partition") or default_partition
            )
            sample_size = (
                _parse_optional_int(row.get(col_n)) if col_n else None
            )
            if sample_size is None:
                sample_size = _parse_optional_int(meta_def.get("sample_size")) or default_sample_size

            lims = meta_def.get("limitations") if isinstance(meta_def.get("limitations"), list) else default_limitations
            metrics.append(
                c.Metric(
                    name=f"{model_name} · {metric_name}",
                    value=val,
                    metadata=c.Metadata(
                        model=model_name,
                        artifact_version=artifact_version,
                        source=EVAL_CSV_FILENAME,
                        sha256=eval_csv_sha256,
                        unit=unit,
                        period_start=default_period_start,
                        period_end=default_period_end,
                        partition=partition,  # type: ignore[arg-type]
                        sample_size=sample_size,
                        limitations=list(lims),
                        provisional=bool(dict_payload.get("provisional", False)),
                    ),
                )
            )
    else:
        ignored = {
            col_model,
            lowered.get("partition"),
            lowered.get("particion"),
            lowered.get("sample_size"),
            lowered.get("n"),
            lowered.get("source"),
            lowered.get("fuente"),
            lowered.get("unit"),
            lowered.get("unidad"),
        }
        metric_cols = [f for f in fieldnames if f not in ignored]
        if not metric_cols:
            raise MD4ArtifactCorruptedError("No se encontraron columnas de métricas en evaluación MD4")

        col_part = lowered.get("partition") or lowered.get("particion")
        col_n = lowered.get("sample_size") or lowered.get("n")
        for row in rows:
            model_name = (row.get(col_model) or "").strip()
            if not model_name:
                raise MD4ArtifactCorruptedError("Fila de evaluación sin nombre de modelo")
            row_part = _normalize_partition((row.get(col_part) if col_part else None) or default_partition)
            row_n = _parse_optional_int(row.get(col_n)) if col_n else default_sample_size
            for mcol in metric_cols:
                raw_val = row.get(mcol)
                if raw_val is None or str(raw_val).strip() == "":
                    continue
                val = _parse_finite_float(raw_val, f"{model_name}:{mcol}")
                meta_def = metric_defs.get(mcol, {})
                if not isinstance(meta_def, dict):
                    meta_def = {}
                unit = str(meta_def.get("unit") or "proporción")
                partition = _normalize_partition(meta_def.get("partition") or row_part)
                sample_size = _parse_optional_int(meta_def.get("sample_size")) or row_n
                lims = (
                    meta_def.get("limitations")
                    if isinstance(meta_def.get("limitations"), list)
                    else default_limitations
                )
                metrics.append(
                    c.Metric(
                        name=f"{model_name} · {mcol}",
                        value=val,
                        metadata=c.Metadata(
                            model=model_name,
                            artifact_version=artifact_version,
                            source=EVAL_CSV_FILENAME,
                            sha256=eval_csv_sha256,
                            unit=unit,
                            period_start=default_period_start,
                            period_end=default_period_end,
                            partition=partition,  # type: ignore[arg-type]
                            sample_size=sample_size,
                            limitations=list(lims),
                            provisional=bool(dict_payload.get("provisional", False)),
                        ),
                    )
                )

    if not metrics:
        raise MD4ArtifactCorruptedError("No se cargaron métricas válidas desde las evidencias MD4")

    notes: list[str] = []
    raw_notes = dict_payload.get("notes")
    if isinstance(raw_notes, list):
        notes.extend(str(item) for item in raw_notes if str(item).strip())
    for key, defn in metric_defs.items():
        if isinstance(defn, dict):
            desc = defn.get("definition") or defn.get("descripcion")
            formula = defn.get("formula")
            if desc:
                line = f"{key}: {desc}"
                if formula:
                    line += f" (fórmula: {formula})"
                notes.append(line)
    notes.extend(
        [
            "El modo interactivo ejecuta exclusivamente SBERT (all-MiniLM-L6-v2, 384D) sobre vectores precomputados.",
            "TF-IDF y LSA (200D) se muestran únicamente como referencia de evaluación offline; no son motores interactivos.",
            "No existe evaluación humana PPS/Kappa; las métricas no demuestran preferencia de usuarios ni personalización.",
        ]
    )

    envelope_meta = c.Metadata(
        model="SBERT all-MiniLM-L6-v2 (comparado vs LSA y TF-IDF)",
        artifact_version=artifact_version,
        source=f"{EVAL_CSV_FILENAME} + {EVAL_DICT_FILENAME}",
        sha256=eval_csv_sha256,
        unit="métricas automáticas top-5",
        period_start=default_period_start,
        period_end=default_period_end,
        partition=default_partition,  # type: ignore[arg-type]
        sample_size=default_sample_size,
        limitations=list(default_limitations),
        provisional=bool(dict_payload.get("provisional", False)),
    )

    return MD4EvaluationData(
        evaluation=c.Evaluation(metrics=metrics, notes=notes, series=[]),
        metadata=envelope_meta,
    )
