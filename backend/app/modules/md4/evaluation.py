"""Carga y validación rigurosa de evidencias automáticas de evaluación MD4."""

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
    EVAL_COUNTS_CSV_FILENAME,
    EVAL_DICT_FILENAME,
    EVAL_STATUS_FILENAME,
    EVAL_SUMMARY_CSV_FILENAME,
    MD4ArtifactCorruptedError,
    sha256_file,
)


@dataclass(slots=True, frozen=True)
class MD4EvaluationData:
    evaluation: c.Evaluation
    metadata: c.Metadata


_ALLOWED_PARTITIONS = {
    "desarrollo",
    "entrenamiento",
    "validacion",
    "test",
    "test_retrospectivo",
    "no_aplica",
}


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


def _normalize_partition(raw: Any, *, default: str = "no_aplica") -> str:
    if raw is None or not str(raw).strip():
        return default
    text = str(raw).strip().lower()
    if text not in _ALLOWED_PARTITIONS:
        raise MD4ArtifactCorruptedError(f"Partición científica no reconocida: {text}")
    return text


def _load_real_summary_evaluation(
    *,
    summary_csv_path: Path,
    counts_csv_path: Path | None,
    eval_dict_path: Path,
    eval_status_path: Path | None,
    artifact_version: str,
) -> MD4EvaluationData:
    dict_payload = json.loads(eval_dict_path.read_text(encoding="utf-8"))
    formulas = dict_payload.get("formulas") or {}
    dict_estado = str(dict_payload.get("estado") or "DEFINICIONES_POR_RATIFICAR")

    status_payload: dict[str, Any] = {}
    if eval_status_path is not None and eval_status_path.is_file():
        status_payload = json.loads(eval_status_path.read_text(encoding="utf-8"))

    with summary_csv_path.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        raise MD4ArtifactCorruptedError("md4_aporte_vs_jerarquia.csv está vacío")

    # Filtrar estrictamente el régimen completo @ k=5 documentado para la comparación SBERT/LSA/TFIDF.
    selected_rows = [
        r for r in rows if (r.get("regimen") or "").strip() == "completo" and (r.get("k") or "").strip() == "5"
    ]
    if not selected_rows:
        raise MD4ArtifactCorruptedError("No existen filas regimen='completo', k=5 en md4_aporte_vs_jerarquia.csv")

    expected_models = ("SBERT", "LSA", "TFIDF")
    by_model: dict[str, dict[str, str]] = {}
    for row in selected_rows:
        m = (row.get("modelo") or "").strip()
        if not m:
            raise MD4ArtifactCorruptedError("Fila sin modelo en md4_aporte_vs_jerarquia.csv")
        if m in by_model:
            raise MD4ArtifactCorruptedError(f"Fila duplicada para modelo {m} en regimen='completo', k=5")
        by_model[m] = row

    if set(by_model) != set(expected_models):
        raise MD4ArtifactCorruptedError(
            f"Modelos incompletos o inesperados en evaluación: {sorted(by_model)} vs {list(expected_models)}"
        )

    if counts_csv_path is None or not counts_csv_path.is_file():
        raise MD4ArtifactCorruptedError(
            f"Falta {EVAL_COUNTS_CSV_FILENAME} para verificar consistencia de conteos y denominadores"
        )

    with counts_csv_path.open("r", encoding="utf-8", newline="") as fh:
        counts_rows = list(csv.DictReader(fh))
    counts_by_model: dict[str, dict[str, str]] = {}
    for crow in counts_rows:
        if (crow.get("regimen") or "").strip() == "completo" and (crow.get("k") or "").strip() == "5":
            cm = (crow.get("modelo") or "").strip()
            if cm in counts_by_model:
                raise MD4ArtifactCorruptedError(f"Fila duplicada en conteos para modelo {cm}")
            counts_by_model[cm] = crow

    if set(counts_by_model) != set(expected_models):
        raise MD4ArtifactCorruptedError(
            f"Modelos incompletos en {EVAL_COUNTS_CSV_FILENAME}: {sorted(counts_by_model)}"
        )

    selected = [by_model[m] for m in expected_models]
    summary_sha = sha256_file(summary_csv_path)
    base_limitations = [
        "Evaluación automática estructural sin evaluación humana completa (PPS/Kappa).",
        "No demuestra preferencia humana, eficacia comercial ni personalización por usuario.",
        "TF-IDF y LSA (200D) figuran solo como comparadores históricos offline; la demo ejecuta SBERT precomputado.",
    ]

    metrics: list[c.Metric] = []
    sample_d: int | None = None

    metric_specs = [
        ("TCC@5 (cobertura top-5)", "TCC_at_k", "proporción de cobertura @5", False),
        ("TCMG@5 (mismo macrogrupo)", "TCMG_at_k_PROPUESTA", "proporción mismo macrogrupo @5", True),
        ("TCTipo@5 (mismo tipo)", "TCTipo_at_k_PROPUESTA", "proporción mismo product_type_name @5", True),
    ]

    for row in selected:
        model_raw = (row.get("modelo") or "").strip()
        model_label = "TF-IDF" if model_raw == "TFIDF" else model_raw
        d_val = _parse_optional_int(row.get("D"))
        if d_val is None or d_val <= 0:
            raise MD4ArtifactCorruptedError(f"Denominador D inválido en evaluación para {model_raw}")
        if sample_d is None:
            sample_d = d_val
        elif sample_d != d_val:
            raise MD4ArtifactCorruptedError(
                f"Denominador D inconsistente entre modelos: {sample_d} vs {d_val} ({model_raw})"
            )

        crow = counts_by_model[model_raw]
        c_den = _parse_optional_int(crow.get("denominador"))
        c_vec = _parse_optional_int(crow.get("vecinos"))
        c_mg = _parse_optional_int(crow.get("macrogrupo_igual"))
        c_tipo = _parse_optional_int(crow.get("tipo_igual"))
        c_vac = _parse_optional_int(crow.get("vacantes"))
        r_rec = _parse_optional_int(row.get("recuperados"))
        r_vac = _parse_optional_int(row.get("vacantes"))
        if None in (c_den, c_vec, c_mg, c_tipo, c_vac, r_rec, r_vac):
            raise MD4ArtifactCorruptedError(f"Conteos inválidos en evaluación para {model_raw}")
        assert c_den is not None and c_vec is not None and c_mg is not None and c_tipo is not None
        if c_den != d_val or c_vec != r_rec or c_vac != r_vac:
            raise MD4ArtifactCorruptedError(
                f"Inconsistencia entre resumen y conteos para {model_raw}"
            )

        tcc_val = _parse_finite_float(row.get("TCC_at_k"), f"{model_label}:TCC_at_k")
        tcmg_val = _parse_finite_float(row.get("TCMG_at_k_PROPUESTA"), f"{model_label}:TCMG_at_k_PROPUESTA")
        tctipo_val = _parse_finite_float(row.get("TCTipo_at_k_PROPUESTA"), f"{model_label}:TCTipo_at_k_PROPUESTA")
        if not math.isclose(c_vec / d_val, tcc_val, abs_tol=1e-6):
            raise MD4ArtifactCorruptedError(
                f"Inconsistencia TCC@5 para {model_raw}: {c_vec}/{d_val} != {tcc_val}"
            )
        if not math.isclose(c_mg / d_val, tcmg_val, abs_tol=1e-6):
            raise MD4ArtifactCorruptedError(
                f"Inconsistencia TCMG@5 para {model_raw}: {c_mg}/{d_val} != {tcmg_val}"
            )
        if not math.isclose(c_tipo / d_val, tctipo_val, abs_tol=1e-6):
            raise MD4ArtifactCorruptedError(
                f"Inconsistencia TCTipo@5 para {model_raw}: {c_tipo}/{d_val} != {tctipo_val}"
            )

        estado_def = (row.get("estado_definiciones") or dict_estado).strip()

        for label, col_name, unit, is_proposed in metric_specs:
            val = _parse_finite_float(row.get(col_name), f"{model_label}:{col_name}")
            if not (0.0 <= val <= 1.0):
                raise MD4ArtifactCorruptedError(
                    f"Métrica de proporción fuera de rango [0, 1] para {model_label}:{col_name}"
                )
            lims = list(base_limitations)
            if is_proposed:
                lims.append(f"Definición marcada en evidencia original como {estado_def}.")
            metrics.append(
                c.Metric(
                    name=f"{model_label} · {label}",
                    value=val,
                    metadata=c.Metadata(
                        model=model_label,
                        artifact_version=artifact_version,
                        source=EVAL_SUMMARY_CSV_FILENAME,
                        sha256=summary_sha,
                        unit=unit,
                        period_start=None,
                        period_end=None,
                        partition="no_aplica",
                        sample_size=d_val,
                        limitations=lims,
                        provisional=is_proposed,
                    ),
                )
            )

    notes: list[str] = [
        f"Estado de definiciones en {EVAL_DICT_FILENAME}: {dict_estado}.",
    ]
    if status_payload:
        notes.append(
            f"Estado Semana 12 ({EVAL_STATUS_FILENAME}): {status_payload.get('estado', 'NO_DECLARADO')}; "
            f"invariantes_aprobadas={status_payload.get('invariantes_aprobadas')}, "
            f"evaluacion_humana_real={status_payload.get('evaluacion_humana_real')}. "
            "Nota: este estado refleja únicamente la ausencia de evaluación humana PPS/Kappa (fuera de alcance) "
            "y no invalida la evaluación automática ni la demostración."
        )
    for key in ("TCC@k", "TCMG@k", "TCTipo@k"):
        if isinstance(formulas.get(key), str):
            notes.append(f"{key}: {formulas[key]}")

    for model_raw in expected_models:
        crow = counts_by_model[model_raw]
        notes.append(
            f"Conteos reales {crow.get('modelo')} @5 (regimen=completo): "
            f"vecinos={crow.get('vecinos')}/{crow.get('denominador')}, "
            f"mismo_macrogrupo={crow.get('macrogrupo_igual')}, "
            f"mismo_tipo={crow.get('tipo_igual')}, vacantes={crow.get('vacantes')}."
        )

    notes.extend(base_limitations)

    envelope_meta = c.Metadata(
        model="SBERT all-MiniLM-L6-v2 (comparado vs LSA 200D y TF-IDF)",
        artifact_version=artifact_version,
        source=f"{EVAL_SUMMARY_CSV_FILENAME} + {EVAL_DICT_FILENAME}",
        sha256=summary_sha,
        unit="proporción estructural @5 (30 consultas × 5 vecinos, D=150)",
        period_start=None,
        period_end=None,
        partition="no_aplica",
        sample_size=sample_d,
        limitations=base_limitations,
        provisional=True,
    )
    return MD4EvaluationData(
        evaluation=c.Evaluation(metrics=metrics, notes=notes, series=[]),
        metadata=envelope_meta,
    )


def load_md4_evaluation(
    *,
    eval_csv_path: Path,
    eval_dict_path: Path,
    eval_csv_sha256: str,
    artifact_version: str,
    eval_summary_csv_path: Path | None = None,
    eval_counts_csv_path: Path | None = None,
    eval_status_json_path: Path | None = None,
) -> MD4EvaluationData:
    """Construye c.Evaluation exclusivamente desde evidencias verificadas en disco sin inventar metadatos."""
    if eval_summary_csv_path is not None and eval_summary_csv_path.is_file():
        return _load_real_summary_evaluation(
            summary_csv_path=eval_summary_csv_path,
            counts_csv_path=eval_counts_csv_path,
            eval_dict_path=eval_dict_path,
            eval_status_path=eval_status_json_path,
            artifact_version=artifact_version,
        )

    try:
        dict_payload = json.loads(eval_dict_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise MD4ArtifactCorruptedError("No se pudo leer md4_diccionario_metricas.json") from exc

    if not isinstance(dict_payload, dict):
        raise MD4ArtifactCorruptedError("md4_diccionario_metricas.json debe ser un objeto JSON")

    metric_defs = dict_payload.get("metrics") or dict_payload.get("formulas") or {}
    if not isinstance(metric_defs, dict):
        metric_defs = {}

    default_partition = _normalize_partition(dict_payload.get("partition"), default="no_aplica")
    default_sample_size = _parse_optional_int(dict_payload.get("sample_size"))
    default_period_start = _parse_optional_date(dict_payload.get("period_start"))
    default_period_end = _parse_optional_date(dict_payload.get("period_end"))
    default_limitations = dict_payload.get("limitations")
    if not isinstance(default_limitations, list) or not all(isinstance(x, str) for x in default_limitations):
        default_limitations = [
            "Evaluación automática estructural sobre catálogo; no mide preferencia humana ni eficacia comercial.",
            "Sin evaluación humana PPS/Kappa; TF-IDF y LSA figuran solo como comparadores históricos.",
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
        raise MD4ArtifactCorruptedError("Falta columna model/modelo en CSV de evaluación MD4")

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
            unit = ((row.get(col_unit) or "").strip() if col_unit else "") or str(
                meta_def.get("unit") or ""
            )
            if not unit:
                raise MD4ArtifactCorruptedError(f"Unidad no declarada en evidencia para {metric_name}")
            partition = _normalize_partition(
                (row.get(col_part) if col_part else None) or meta_def.get("partition"),
                default=default_partition,
            )
            sample_size = _parse_optional_int(row.get(col_n)) if col_n else None
            if sample_size is None:
                sample_size = _parse_optional_int(meta_def.get("sample_size")) or default_sample_size

            lims = (
                meta_def.get("limitations")
                if isinstance(meta_def.get("limitations"), list)
                else default_limitations
            )
            is_prov = bool(meta_def.get("provisional", dict_payload.get("provisional", False)))
            metrics.append(
                c.Metric(
                    name=f"{model_name} · {metric_name}",
                    value=val,
                    metadata=c.Metadata(
                        model=model_name,
                        artifact_version=artifact_version,
                        source=eval_csv_path.name,
                        sha256=eval_csv_sha256,
                        unit=unit,
                        period_start=default_period_start,
                        period_end=default_period_end,
                        partition=partition,  # type: ignore[arg-type]
                        sample_size=sample_size,
                        limitations=list(lims),
                        provisional=is_prov,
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
            row_part = _normalize_partition(
                row.get(col_part) if col_part else None,
                default=default_partition,
            )
            row_n = _parse_optional_int(row.get(col_n)) if col_n else default_sample_size
            for mcol in metric_cols:
                raw_val = row.get(mcol)
                if raw_val is None or str(raw_val).strip() == "":
                    continue
                val = _parse_finite_float(raw_val, f"{model_name}:{mcol}")
                meta_def = metric_defs.get(mcol, {})
                if not isinstance(meta_def, dict):
                    meta_def = {}
                unit = str(meta_def.get("unit") or "")
                if not unit:
                    raise MD4ArtifactCorruptedError(f"Unidad no declarada en diccionario para {mcol}")
                partition = _normalize_partition(meta_def.get("partition"), default=row_part)
                sample_size = _parse_optional_int(meta_def.get("sample_size")) or row_n
                lims = (
                    meta_def.get("limitations")
                    if isinstance(meta_def.get("limitations"), list)
                    else default_limitations
                )
                is_prov = bool(meta_def.get("provisional", dict_payload.get("provisional", False)))
                metrics.append(
                    c.Metric(
                        name=f"{model_name} · {mcol}",
                        value=val,
                        metadata=c.Metadata(
                            model=model_name,
                            artifact_version=artifact_version,
                            source=eval_csv_path.name,
                            sha256=eval_csv_sha256,
                            unit=unit,
                            period_start=default_period_start,
                            period_end=default_period_end,
                            partition=partition,  # type: ignore[arg-type]
                            sample_size=sample_size,
                            limitations=list(lims),
                            provisional=is_prov,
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
        elif isinstance(defn, str):
            notes.append(f"{key}: {defn}")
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
        source=f"{eval_csv_path.name} + {eval_dict_path.name}",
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


__all__ = ["EVAL_COUNTS_CSV_FILENAME", "EVAL_STATUS_FILENAME", "EVAL_SUMMARY_CSV_FILENAME", "MD4EvaluationData", "load_md4_evaluation"]
