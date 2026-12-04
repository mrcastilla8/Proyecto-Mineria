"""Lógica de inferencia y evaluación científica para MD3."""
from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Any

from fastapi import HTTPException

from app.core import contracts as c
from app.modules.md3.artifacts import (
    BASE_LIMITATIONS,
    CUTOFF_DATE,
    FORECAST_TEST_FILENAME,
    FORECAST_VAL_FILENAME,
    METRICS_TEST_FILENAME,
    RANKING_VAL_FILENAME,
    RESIDUALS_FILENAME,
    RETROSPECTIVE_LIMITATION,
    Md3Bundle,
)

FORECAST_START = date(2020, 6, 4)
FORECAST_END = date(2020, 6, 10)
VAL_START = date(2020, 2, 15)
VAL_END = date(2020, 5, 29)
TEST_START = date(2020, 6, 4)
TEST_END = date(2020, 9, 16)

CORE_MODELS = ("SARIMA_101_011_7", "naive", "ETS_tN_sN_d0")
VALIDATION_COMPARATORS = ("SARIMA_101_111_7", "media28", "media7", "snaive7")


def _finite(value: float, label: str) -> float:
    if not math.isfinite(value):
        raise ValueError(f"Valor no finito en {label}")
    return value


def _forecast_from_state(state_payload: dict[str, Any], horizon: int) -> list[float]:
    """Ejecuta la iteración espacio-estado Kalman (Z*x + d, x' = T*x + c)."""
    design: list[float] = state_payload["design"]
    transition: list[list[float]] = state_payload["transition"]
    state_intercept: list[float] = state_payload["state_intercept"]
    obs_intercept: float = float(state_payload["obs_intercept"])
    state: list[float] = [float(v) for v in state_payload["predicted_state"]]
    dim = len(state)

    predictions: list[float] = []
    for step in range(horizon):
        y_hat = math.fsum(z * s for z, s in zip(design, state)) + obs_intercept
        y_hat = _finite(y_hat, f"pronóstico paso {step + 1}")
        if y_hat < 0:
            raise ValueError(f"Pronóstico negativo inesperado en paso {step + 1}")
        predictions.append(y_hat)
        state = [
            math.fsum(transition[i][j] * state[j] for j in range(dim)) + state_intercept[i]
            for i in range(dim)
        ]
    return predictions


def get_series(bundle: Md3Bundle, start: date | None, end: date | None) -> c.Scientific[list[c.Point]]:
    if start and end and (end < start or (end - start).days > 730):
        raise HTTPException(422, "Rango visual inválido: máximo 730 días")
    if (start and start > CUTOFF_DATE) or (end and end > CUTOFF_DATE):
        raise HTTPException(422, "El histórico admisible termina el 2020-06-03")

    points = [
        pt
        for pt in bundle.daily_series
        if (start is None or pt.date >= start) and (end is None or pt.date <= end)
    ]
    period_start = points[0].date if points else None
    period_end = points[-1].date if points else None

    metadata = c.Metadata(
        model="serie-diaria-hm",
        artifact_version="md3-v3",
        source="hm-md3-serie-diaria-preparada",
        sha256=bundle.series_sha256,
        unit="registros diarios",
        period_start=period_start,
        period_end=period_end,
        partition="desarrollo",
        sample_size=len(points),
        limitations=[BASE_LIMITATIONS[0], "Serie limitada hasta el corte de entrenamiento 2020-06-03."],
        provisional=False,
    )
    return c.Scientific[list[c.Point]](data=points, metadata=metadata)


def get_forecast(bundle: Md3Bundle, horizon: int) -> c.Scientific[list[c.Point]]:
    if horizon != 7:
        raise HTTPException(422, "El horizonte admitido es exactamente 7 días")

    values = _forecast_from_state(bundle.state, horizon)
    points = [
        c.Point(date=FORECAST_START + timedelta(days=idx), value=val)
        for idx, val in enumerate(values)
    ]
    metadata = c.Metadata(
        model="SARIMA_101_011_7",
        artifact_version=str(bundle.state["artifact_version"]),
        source="hm-md3-sarima-refit-623",
        sha256=str(bundle.state["source_pkl_sha256"]),
        unit="registros diarios",
        period_start=FORECAST_START,
        period_end=FORECAST_END,
        partition="test_retrospectivo",
        sample_size=len(points),
        limitations=[
            *BASE_LIMITATIONS,
            RETROSPECTIVE_LIMITATION,
            "No se presentan intervalos de predicción porque los artefactos congelados evalúan pronóstico puntual.",
        ],
        provisional=False,
    )
    return c.Scientific[list[c.Point]](data=points, metadata=metadata)


def _metric_meta(
    *,
    model: str,
    source: str,
    sha256: str,
    unit: str,
    period_start: date,
    period_end: date,
    partition: str,
    sample_size: int,
    limitations: list[str],
) -> c.Metadata:
    return c.Metadata(
        model=model,
        artifact_version="md3-v3",
        source=source,
        sha256=sha256,
        unit=unit,
        period_start=period_start,
        period_end=period_end,
        partition=partition,  # type: ignore[arg-type]
        sample_size=sample_size,
        limitations=limitations,
        provisional=False,
    )


def _build_rolling_series(
    rows: list[dict[str, str]],
    *,
    model_name: str,
    series_prefix: str,
    partition: str,
    source: str,
    sha256: str,
    period_start: date,
    period_end: date,
    origin: date | None,
    limitations: list[str],
    include_observed_and_residual: bool,
) -> list[c.EvaluationSeries]:
    filtered = sorted(
        (r for r in rows if r["modelo"] == model_name),
        key=lambda r: r["objetivo"],
    )
    if not filtered:
        return []

    obs_points: list[c.EvaluationDatum] = []
    pred_points: list[c.EvaluationDatum] = []
    res_points: list[c.EvaluationDatum] = []
    for row in filtered:
        target = date.fromisoformat(row["objetivo"])
        observed = _finite(float(row["observado"]), f"{series_prefix} observado")
        predicted = _finite(float(row["prediccion"]), f"{series_prefix} prediccion")
        obs_points.append(c.EvaluationDatum(date=target, value=observed))
        pred_points.append(c.EvaluationDatum(date=target, value=predicted))
        res_points.append(c.EvaluationDatum(date=target, value=observed - predicted))

    common_meta = _metric_meta(
        model=model_name,
        source=source,
        sha256=sha256,
        unit="registros diarios",
        period_start=period_start,
        period_end=period_end,
        partition=partition,
        sample_size=len(filtered),
        limitations=limitations,
    )
    series: list[c.EvaluationSeries] = []
    if include_observed_and_residual:
        series.append(
            c.EvaluationSeries(
                name=f"{series_prefix}_observado",
                kind="observado",
                origin=origin,
                points=obs_points,
                metadata=common_meta,
            )
        )
    series.append(
        c.EvaluationSeries(
            name=f"{series_prefix}_pronosticado",
            kind="pronosticado",
            origin=origin,
            points=pred_points,
            metadata=common_meta,
        )
    )
    if include_observed_and_residual:
        series.append(
            c.EvaluationSeries(
                name=f"{series_prefix}_residuo",
                kind="residuo",
                origin=origin,
                points=res_points,
                metadata=common_meta,
            )
        )
    return series


def get_evaluation(bundle: Md3Bundle) -> c.Scientific[c.Evaluation]:
    metrics: list[c.Metric] = []
    val_by_model = {row["name"]: row for row in bundle.ranking_val}
    test_by_model = {row["modelo"]: row for row in bundle.metrics_test}

    # 1. Validación cronológica (criterio de selección v3)
    val_limits = [*BASE_LIMITATIONS, "Evaluación de 15 orígenes rodantes (h=7) usada para elegir el modelo final."]
    for model_name in (*CORE_MODELS, *VALIDATION_COMPARATORS):
        row = val_by_model[model_name]
        short = {
            "SARIMA_101_011_7": "sarima",
            "naive": "naive",
            "ETS_tN_sN_d0": "ets",
        }.get(model_name, model_name.lower())
        stat_keys = ("mae", "rmse", "sesgo") if model_name in CORE_MODELS else ("mae",)
        for stat in stat_keys:
            metrics.append(
                c.Metric(
                    name=f"validacion_{short}_{stat}",
                    value=_finite(float(row[stat]), f"val {model_name} {stat}"),
                    metadata=_metric_meta(
                        model=model_name,
                        source="hm-md3-ranking-validacion-15-origenes",
                        sha256=bundle.evidence_sha256[RANKING_VAL_FILENAME],
                        unit="registros diarios",
                        period_start=VAL_START,
                        period_end=VAL_END,
                        partition="validacion",
                        sample_size=105,
                        limitations=val_limits,
                    ),
                )
            )

    # 2. Test retrospectivo (descriptivo, no reajusta selección)
    test_limits = [*BASE_LIMITATIONS, RETROSPECTIVE_LIMITATION]
    for model_name in CORE_MODELS:
        row = test_by_model[model_name]
        short = {"SARIMA_101_011_7": "sarima", "naive": "naive", "ETS_tN_sN_d0": "ets"}[model_name]
        for stat in ("mae", "rmse", "sesgo"):
            metrics.append(
                c.Metric(
                    name=f"test_retrospectivo_{short}_{stat}",
                    value=_finite(float(row[stat]), f"test {model_name} {stat}"),
                    metadata=_metric_meta(
                        model=model_name,
                        source="hm-md3-metricas-test-retrospectivo",
                        sha256=bundle.evidence_sha256[METRICS_TEST_FILENAME],
                        unit="registros diarios",
                        period_start=TEST_START,
                        period_end=TEST_END,
                        partition="test_retrospectivo",
                        sample_size=105,
                        limitations=test_limits,
                    ),
                )
            )

    # 3. Diagnóstico Ljung-Box de residuos
    for row in bundle.residuals_diag:
        model_name = row["modelo"]
        short = "sarima" if model_name == "SARIMA_101_011_7" else "ets"
        lag = row["lag"]
        metrics.append(
            c.Metric(
                name=f"residuos_{short}_ljung_box_pvalue_lag{lag}",
                value=_finite(float(row["ljung_box_pvalue"]), f"ljung-box {model_name} lag {lag}"),
                metadata=_metric_meta(
                    model=model_name,
                    source="hm-md3-diagnosticos-residuos",
                    sha256=bundle.evidence_sha256[RESIDUALS_FILENAME],
                    unit="p-valor Ljung-Box",
                    period_start=bundle.daily_series[0].date,
                    period_end=CUTOFF_DATE,
                    partition="desarrollo",
                    sample_size=int(row["n"]),
                    limitations=["Prueba de autocorrelación residual sobre los primeros 623 días."],
                ),
            )
        )

    series: list[c.EvaluationSeries] = []
    series.extend(
        _build_rolling_series(
            bundle.forecasts_val,
            model_name="SARIMA_101_011_7",
            series_prefix="validacion_sarima",
            partition="validacion",
            source="hm-md3-pronosticos-validacion-15-origenes",
            sha256=bundle.evidence_sha256[FORECAST_VAL_FILENAME],
            period_start=VAL_START,
            period_end=VAL_END,
            origin=None,
            limitations=val_limits,
            include_observed_and_residual=True,
        )
    )
    series.extend(
        _build_rolling_series(
            bundle.forecasts_test,
            model_name="SARIMA_101_011_7",
            series_prefix="test_retrospectivo_sarima",
            partition="test_retrospectivo",
            source="hm-md3-pronosticos-test-retrospectivo",
            sha256=bundle.evidence_sha256[FORECAST_TEST_FILENAME],
            period_start=TEST_START,
            period_end=TEST_END,
            origin=CUTOFF_DATE,
            limitations=test_limits,
            include_observed_and_residual=True,
        )
    )
    for model_name, prefix in (("naive", "test_retrospectivo_naive"), ("ETS_tN_sN_d0", "test_retrospectivo_ets")):
        series.extend(
            _build_rolling_series(
                bundle.forecasts_test,
                model_name=model_name,
                series_prefix=prefix,
                partition="test_retrospectivo",
                source="hm-md3-pronosticos-test-retrospectivo",
                sha256=bundle.evidence_sha256[FORECAST_TEST_FILENAME],
                period_start=TEST_START,
                period_end=TEST_END,
                origin=CUTOFF_DATE,
                limitations=test_limits,
                include_observed_and_residual=False,
            )
        )

    notes = [
        "Selección congelada en validación (protocolo v3, criterio MAE con tolerancia 1%): SARIMA(1,0,1)(0,1,1,7) con MAE=7,768.402 frente a Naive (7,969.705) y ETS_tN_sN_d0 (8,074.413).",
        "El refit persistido cubre 623 días (2018-09-20 a 2020-06-03) y es independiente de los 15 modelos por origen evaluados en ventanas rodantes de 7 días.",
        "La evaluación en test (2020-06-04 a 2020-09-16, MAE=7,493.826, RMSE=12,175.868, sesgo=-236.131) es retrospectiva: ya había sido inspeccionada antes de la revisión v3 y no reajusta la elección.",
        "La variable objetivo es el recuento diario de registros de transacciones; los modelos no incorporan promociones, inventario ni ventas monetarias.",
    ]

    evaluation = c.Evaluation(metrics=metrics, notes=notes, series=series)
    root_meta = c.Metadata(
        model="SARIMA_101_011_7",
        artifact_version=str(bundle.state["artifact_version"]),
        source="hm-md3-evidencia-semana12",
        sha256=bundle.evidence_sha256[METRICS_TEST_FILENAME],
        unit="registros diarios",
        period_start=VAL_START,
        period_end=TEST_END,
        partition="test_retrospectivo",
        sample_size=105,
        limitations=[*BASE_LIMITATIONS, RETROSPECTIVE_LIMITATION],
        provisional=False,
    )
    return c.Scientific[c.Evaluation](data=evaluation, metadata=root_meta)
