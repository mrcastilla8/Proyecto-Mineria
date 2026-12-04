"""Proveedor de MD2 — Reglas de asociación categórica (MD2-01, MD2-02, MD2-04).

No ejecuta Apriori/FP-Growth online ni carga artefactos al importar.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from app.core import contracts as c
from app.core.settings import module_path

REQUIRED_FILES = (
    "modelos/contrato_cestas.json",
    "modelos/itemsets_frecuentes.csv",
    "modelos/reglas_desarrollo.csv",
    "md2_reglas_congeladas_test.csv",
    "md2_estabilidad_remuestreos.csv",
    "md2_sensibilidad_umbrales.csv",
    "md2_comparacion_algoritmos.csv",
    "md2_resumen_prueba_final.json",
    "md2_estado_semana12.json",
)

DEV_PERIOD_START = date(2018, 9, 20)
DEV_PERIOD_END = date(2020, 6, 30)
TEST_PERIOD_START = date(2020, 7, 1)
TEST_PERIOD_END = date(2020, 9, 22)

MD2_LIMITATIONS = [
    "Cestas binarias por cliente-día sobre product_type_name; no representa causalidad ni compra futura garantizada.",
    "La evaluación en test verifica únicamente 20 reglas congeladas sobre 1,040,904 cestas, no las 1,717 reglas de desarrollo.",
    "Factibilidad por article_id individual permanece fuera del alcance de esta demostración categórica (EVALUACION_INCOMPLETA por SKU).",
]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _resolve_md2_dir() -> Path | None:
    try:
        base = module_path("md2")
    except ValueError:
        return None
    if base is None:
        return None
    if not all((base / rel).is_file() for rel in REQUIRED_FILES):
        return None
    return base


@dataclass(frozen=True)
class IndexedRule:
    rule: c.Rule
    antecedent_set: frozenset[str]


@dataclass(frozen=True)
class MD2Bundle:
    vocabulary: tuple[str, ...]
    vocabulary_set: frozenset[str]
    rules: tuple[IndexedRule, ...]
    n_baskets_dev: int
    n_rules_dev: int
    n_itemsets_dev: int
    n_test: int
    new_rules_test: int
    total_frozen_test: int
    persistent_count: int
    lead_test_confidence: float
    lead_test_lift: float
    n_resamples_ok: int
    j20_mean: float
    j50_mean: float
    apriori_time: float
    fpgrowth_time: float
    apriori_itemsets: int
    fpgrowth_itemsets: int
    sensitivity_metrics: tuple[tuple[str, str, float], ...]
    dev_rules_meta: c.Metadata
    dev_itemsets_meta: c.Metadata
    dev_vocab_meta: c.Metadata
    test_meta: c.Metadata
    stability_meta: c.Metadata
    sensitivity_meta: c.Metadata
    algo_meta: c.Metadata


class MD2Provider:
    """Proveedor determinista para consulta de vocabulario, reglas y evaluación MD2."""

    def __init__(self) -> None:
        self._cache_key: tuple[str, tuple[tuple[str, int, int], ...]] | None = None
        self._bundle: MD2Bundle | None = None

    def _compute_cache_key(self, base: Path) -> tuple[str, tuple[tuple[str, int, int], ...]]:
        signatures = tuple(
            (rel, st.st_mtime_ns, st.st_size)
            for rel in REQUIRED_FILES
            for st in [(base / rel).stat()]
        )
        return (str(base), signatures)

    def _load(self) -> MD2Bundle:
        base = _resolve_md2_dir()
        if base is None:
            self._cache_key = None
            self._bundle = None
            raise HTTPException(503, "Artefactos MD2 no disponibles en HM_ARTIFACT_ROOT")

        cache_key = self._compute_cache_key(base)
        if self._cache_key == cache_key and self._bundle is not None:
            return self._bundle

        try:
            bundle = self._build_bundle(base)
        except (ValueError, KeyError, TypeError, json.JSONDecodeError, csv.Error, UnicodeDecodeError, OSError) as exc:
            self._cache_key = None
            self._bundle = None
            raise HTTPException(503, "Artefactos MD2 inválidos o corruptos") from exc

        self._cache_key = cache_key
        self._bundle = bundle
        return bundle

    def _build_bundle(self, base: Path) -> MD2Bundle:
        rules_path = base / "modelos/reglas_desarrollo.csv"

        contract_path = base / "modelos/contrato_cestas.json"
        contract = json.loads(contract_path.read_text(encoding="utf-8"))
        raw_vocab = [str(item) for item in contract["vocabulario"]]
        if not raw_vocab:
            raise ValueError("El vocabulario de contrato_cestas.json está vacío")
        if len(set(raw_vocab)) != len(raw_vocab):
            raise ValueError("El vocabulario de contrato_cestas.json contiene duplicados")
        vocab = tuple(sorted(raw_vocab))
        vocab_set = frozenset(vocab)

        itemsets_path = base / "modelos/itemsets_frecuentes.csv"
        itemsets_rows = _read_csv(itemsets_path)
        n_itemsets_dev = int(contract["n_itemsets"])
        if len(itemsets_rows) != n_itemsets_dev:
            raise ValueError(
                f"Cantidad de itemsets ({len(itemsets_rows)}) no coincide con n_itemsets ({n_itemsets_dev})"
            )

        indexed_rules: list[IndexedRule] = []
        seen_rules: set[tuple[frozenset[str], str]] = set()
        for row in _read_csv(rules_path):
            ant = [part.strip() for part in row["ant"].split("|") if part.strip()]
            cons = [part.strip() for part in row["cons"].split("|") if part.strip()]
            if not (1 <= len(ant) <= 2) or len(cons) != 1:
                raise ValueError("Cardinalidad inválida en regla MD2")
            if len(set(ant)) != len(ant):
                raise ValueError("Antecedente contiene categorías duplicadas")
            if any(cat not in vocab_set for cat in (*ant, *cons)):
                raise ValueError("Categoría fuera de vocabulario en regla MD2")
            if set(ant) & set(cons):
                raise ValueError("Antecedente y consecuente se solapan en regla MD2")
            rule_key = (frozenset(ant), cons[0])
            if rule_key in seen_rules:
                raise ValueError("Regla duplicada en reglas_desarrollo.csv")
            seen_rules.add(rule_key)
            confidence = float(row["confidence"])
            support = float(row["support"])
            lift = float(row["lift"])
            if (
                not all(math.isfinite(val) for val in (confidence, support, lift))
                or not (0.0 <= confidence <= 1.0)
                or not (0.0 <= support <= 1.0)
                or lift <= 0.0
            ):
                raise ValueError("Métricas inválidas en regla MD2")
            rule = c.Rule(
                antecedent=ant,
                consequent=cons,
                confidence=confidence,
                support=support,
                lift=lift,
            )
            indexed_rules.append(IndexedRule(rule=rule, antecedent_set=frozenset(ant)))

        n_rules_dev = int(contract["n_reglas"])
        if len(indexed_rules) != n_rules_dev:
            raise ValueError(
                f"Cantidad de reglas ({len(indexed_rules)}) no coincide con n_reglas del contrato ({n_rules_dev})"
            )

        test_summary_path = base / "md2_resumen_prueba_final.json"
        test_summary = json.loads(test_summary_path.read_text(encoding="utf-8"))
        frozen_test_path = base / "md2_reglas_congeladas_test.csv"
        frozen_test_rules = tuple(_read_csv(frozen_test_path))
        expected_frozen = int(test_summary["reglas_congeladas"])
        if len(frozen_test_rules) != expected_frozen:
            raise ValueError(
                f"Reglas congeladas en test ({len(frozen_test_rules)}) difieren de resumen ({expected_frozen})"
            )
        seen_frozen: set[tuple[frozenset[str], str]] = set()
        for row in frozen_test_rules:
            t_ant = [part.strip() for part in row["ant"].split("|") if part.strip()]
            t_cons = [part.strip() for part in row["cons"].split("|") if part.strip()]
            if not (1 <= len(t_ant) <= 2) or len(t_cons) != 1:
                raise ValueError("Cardinalidad inválida en regla congelada de test")
            if len(set(t_ant)) != len(t_ant):
                raise ValueError("Antecedente duplicado en regla congelada de test")
            if any(cat not in vocab_set for cat in (*t_ant, *t_cons)):
                raise ValueError("Categoría fuera de vocabulario en test MD2")
            if set(t_ant) & set(t_cons):
                raise ValueError("Antecedente y consecuente se solapan en test MD2")
            frozen_key = (frozenset(t_ant), t_cons[0])
            if frozen_key in seen_frozen:
                raise ValueError("Regla duplicada en md2_reglas_congeladas_test.csv")
            seen_frozen.add(frozen_key)
            n_xy = int(row["n_XY"])
            conf_t = float(row["confianza_test"])
            lift_t = float(row["lift_test"])
            estado = row["estado"].strip()
            if (
                n_xy < 0
                or not math.isfinite(conf_t)
                or not (0.0 <= conf_t <= 1.0)
                or not math.isfinite(lift_t)
                or lift_t <= 0.0
                or estado not in {"PERSISTENTE", "NO_PERSISTENTE"}
                or (estado == "PERSISTENTE" and n_xy <= 0)
            ):
                raise ValueError("Campos científicos inválidos en regla congelada de test")
        resamples_path = base / "md2_estabilidad_remuestreos.csv"
        resamples = _read_csv(resamples_path)
        resample_ok = [row for row in resamples if row.get("estado") == "OK"]
        if not resample_ok:
            raise ValueError("md2_estabilidad_remuestreos.csv no contiene remuestreos OK")
        j20_vals = [float(row["jaccard20_vs_base"]) for row in resample_ok]
        j50_vals = [float(row["jaccard50_vs_base"]) for row in resample_ok]
        if any(not math.isfinite(v) or not (0.0 <= v <= 1.0) for v in (*j20_vals, *j50_vals)):
            raise ValueError("Valores Jaccard inválidos en md2_estabilidad_remuestreos.csv")
        j20_mean = sum(j20_vals) / len(j20_vals)
        j50_mean = sum(j50_vals) / len(j50_vals)

        sensitivity_path = base / "md2_sensibilidad_umbrales.csv"
        sensitivity = _read_csv(sensitivity_path)
        sensitivity_metrics: list[tuple[str, str, float]] = []
        for row in sensitivity:
            if row.get("estado") == "OK":
                n_val = float(row["n_reglas"])
                if not math.isfinite(n_val) or n_val < 0:
                    raise ValueError("n_reglas inválido en md2_sensibilidad_umbrales.csv")
                sensitivity_metrics.append((row["familia"], row["valor"], n_val))
        if not sensitivity_metrics:
            raise ValueError("md2_sensibilidad_umbrales.csv no contiene filas OK")

        algo_path = base / "md2_comparacion_algoritmos.csv"
        algorithms = _read_csv(algo_path)
        algo_times: dict[str, float] = {}
        algo_itemsets: dict[str, int] = {}
        for row in algorithms:
            wall = float(row["wall_s"])
            n_algo_itemsets = int(row["itemsets"])
            if not math.isfinite(wall) or wall < 0 or n_algo_itemsets <= 0:
                raise ValueError("Métricas inválidas en md2_comparacion_algoritmos.csv")
            algo_times[row["algoritmo"]] = wall
            algo_itemsets[row["algoritmo"]] = n_algo_itemsets
        if "apriori" not in algo_times or "fpgrowth" not in algo_times:
            raise ValueError("Faltan algoritmos apriori/fpgrowth en md2_comparacion_algoritmos.csv")

        n_baskets_dev = int(contract["n_cestas"])
        n_test = int(test_summary["N_test"])
        new_rules_test = int(test_summary["reglas_nuevas_en_test"])
        if n_baskets_dev <= 0 or n_test <= 0 or new_rules_test < 0:
            raise ValueError("Conteos de cestas o test inválidos")

        lead_test = self._find_frozen_rule_in_rows(
            frozen_test_rules, {"Swimsuit", "Swimwear bottom"}, {"Bikini top"}
        )
        lead_test_confidence = float(lead_test["confianza_test"])
        lead_test_lift = float(lead_test["lift_test"])
        if (
            not math.isfinite(lead_test_confidence)
            or not (0.0 <= lead_test_confidence <= 1.0)
            or not math.isfinite(lead_test_lift)
            or lead_test_lift <= 0.0
        ):
            raise ValueError("Métricas de regla auditada en test inválidas")

        persistent_count = sum(
            1
            for row in frozen_test_rules
            if row["estado"].strip() == "PERSISTENTE" and int(row["n_XY"]) > 0
        )

        dev_rules_meta = c.Metadata(
            model="FP-Growth / Apriori (ruleset congelado)",
            artifact_version="md2-v1",
            source="reglas_desarrollo.csv (HM_MD2_Modelos_PRIVADO)",
            sha256=_sha256(rules_path),
            unit="reglas de asociación categórica",
            period_start=DEV_PERIOD_START,
            period_end=DEV_PERIOD_END,
            partition="desarrollo",
            sample_size=n_baskets_dev,
            limitations=MD2_LIMITATIONS,
            provisional=False,
        )
        dev_itemsets_meta = c.Metadata(
            model="Itemsets frecuentes MD2 (FP-Growth / Apriori)",
            artifact_version="md2-v1",
            source="itemsets_frecuentes.csv (HM_MD2_Modelos_PRIVADO)",
            sha256=_sha256(itemsets_path),
            unit="itemsets",
            period_start=DEV_PERIOD_START,
            period_end=DEV_PERIOD_END,
            partition="desarrollo",
            sample_size=n_baskets_dev,
            limitations=MD2_LIMITATIONS,
            provisional=False,
        )
        dev_vocab_meta = c.Metadata(
            model="Contrato de cestas cliente-día MD2",
            artifact_version="md2-v1",
            source="contrato_cestas.json (HM_MD2_Modelos_PRIVADO)",
            sha256=_sha256(contract_path),
            unit="categorías product_type_name",
            period_start=DEV_PERIOD_START,
            period_end=DEV_PERIOD_END,
            partition="desarrollo",
            sample_size=n_baskets_dev,
            limitations=MD2_LIMITATIONS,
            provisional=False,
        )
        test_meta = c.Metadata(
            model="Reglas congeladas MD2 en test",
            artifact_version="md2-v1",
            source="md2_reglas_congeladas_test.csv (HM_MD2_Evidencias)",
            sha256=_sha256(frozen_test_path),
            unit="cestas cliente-día test",
            period_start=TEST_PERIOD_START,
            period_end=TEST_PERIOD_END,
            partition="test",
            sample_size=n_test,
            limitations=MD2_LIMITATIONS,
            provisional=False,
        )
        stability_meta = c.Metadata(
            model="Estabilidad Jaccard en remuestreos 80%",
            artifact_version="md2-v1",
            source="md2_estabilidad_remuestreos.csv (HM_MD2_Evidencias)",
            sha256=_sha256(resamples_path),
            unit="índice Jaccard",
            period_start=DEV_PERIOD_START,
            period_end=DEV_PERIOD_END,
            partition="desarrollo",
            sample_size=n_baskets_dev,
            limitations=MD2_LIMITATIONS,
            provisional=False,
        )
        sensitivity_meta = c.Metadata(
            model="Sensibilidad de umbrales MD2",
            artifact_version="md2-v1",
            source="md2_sensibilidad_umbrales.csv (HM_MD2_Evidencias)",
            sha256=_sha256(sensitivity_path),
            unit="reglas",
            period_start=DEV_PERIOD_START,
            period_end=DEV_PERIOD_END,
            partition="desarrollo",
            sample_size=n_baskets_dev,
            limitations=MD2_LIMITATIONS,
            provisional=False,
        )
        algo_meta = c.Metadata(
            model="Comparación Apriori vs FP-Growth",
            artifact_version="md2-v1",
            source="md2_comparacion_algoritmos.csv (HM_MD2_Evidencias)",
            sha256=_sha256(algo_path),
            unit="segundos",
            period_start=DEV_PERIOD_START,
            period_end=DEV_PERIOD_END,
            partition="desarrollo",
            sample_size=n_baskets_dev,
            limitations=MD2_LIMITATIONS,
            provisional=False,
        )

        return MD2Bundle(
            vocabulary=vocab,
            vocabulary_set=vocab_set,
            rules=tuple(indexed_rules),
            n_baskets_dev=n_baskets_dev,
            n_rules_dev=n_rules_dev,
            n_itemsets_dev=n_itemsets_dev,
            n_test=n_test,
            new_rules_test=new_rules_test,
            total_frozen_test=len(frozen_test_rules),
            persistent_count=persistent_count,
            lead_test_confidence=lead_test_confidence,
            lead_test_lift=lead_test_lift,
            n_resamples_ok=len(resample_ok),
            j20_mean=j20_mean,
            j50_mean=j50_mean,
            apriori_time=algo_times["apriori"],
            fpgrowth_time=algo_times["fpgrowth"],
            apriori_itemsets=algo_itemsets["apriori"],
            fpgrowth_itemsets=algo_itemsets["fpgrowth"],
            sensitivity_metrics=tuple(sensitivity_metrics),
            dev_rules_meta=dev_rules_meta,
            dev_itemsets_meta=dev_itemsets_meta,
            dev_vocab_meta=dev_vocab_meta,
            test_meta=test_meta,
            stability_meta=stability_meta,
            sensitivity_meta=sensitivity_meta,
            algo_meta=algo_meta,
        )

    def status(self) -> c.ModuleStatus:
        if _resolve_md2_dir() is None:
            self._cache_key = None
            self._bundle = None
            return c.ModuleStatus(available=False, reason="Artefactos MD2 no configurados en HM_ARTIFACT_ROOT")
        try:
            self._load()
        except HTTPException as exc:
            return c.ModuleStatus(available=False, reason=str(exc.detail))
        return c.ModuleStatus(available=True, reason="Ruleset MD2 y evidencias listos")

    def artifacts(self) -> list[c.Metadata]:
        if _resolve_md2_dir() is None:
            return []
        try:
            bundle = self._load()
        except HTTPException:
            return []
        return [
            bundle.dev_vocab_meta,
            bundle.dev_itemsets_meta,
            bundle.dev_rules_meta,
            bundle.test_meta,
            bundle.stability_meta,
            bundle.sensitivity_meta,
            bundle.algo_meta,
        ]

    def _categories(self, query_text: str) -> c.Scientific[c.Categories]:
        bundle = self._load()
        needle = query_text.strip().lower()
        items = [cat for cat in bundle.vocabulary if not needle or needle in cat.lower()]
        return c.Scientific[c.Categories](
            data=c.Categories(product_type_names=items),
            metadata=bundle.dev_vocab_meta,
        )

    def _search_rules(self, arguments: dict[str, Any]) -> c.Scientific[list[c.Rule]]:
        bundle = self._load()
        query = c.RuleQuery.model_validate(arguments)
        unknown = [cat for cat in query.categories if cat not in bundle.vocabulary_set]
        if unknown:
            raise HTTPException(422, "Categoría desconocida en vocabulario MD2")

        selected = frozenset(query.categories)
        matches = [item.rule for item in bundle.rules if selected.issubset(item.antecedent_set)]
        matches.sort(
            key=lambda rule: (
                -getattr(rule, query.sort_by),
                -rule.confidence,
                -rule.lift,
                -rule.support,
                tuple(rule.antecedent),
                tuple(rule.consequent),
            )
        )
        return c.Scientific[list[c.Rule]](
            data=matches[: query.limit],
            metadata=bundle.dev_rules_meta,
        )

    def _find_frozen_rule_in_rows(
        self,
        rows: tuple[dict[str, str], ...],
        antecedent: set[str],
        consequent: set[str],
    ) -> dict[str, str]:
        for row in rows:
            row_ant = {part.strip() for part in row["ant"].split("|") if part.strip()}
            row_cons = {part.strip() for part in row["cons"].split("|") if part.strip()}
            if row_ant == antecedent and row_cons == consequent:
                return row
        raise ValueError("Regla auditada Swimsuit + Swimwear bottom -> Bikini top no encontrada en test")

    def _evaluation(self) -> c.Scientific[c.Evaluation]:
        bundle = self._load()
        persistent_count = bundle.persistent_count
        total_frozen = bundle.total_frozen_test

        metrics = [
            c.Metric(
                name="Reglas congeladas persistentes en test",
                value=float(persistent_count),
                metadata=bundle.test_meta.model_copy(update={"unit": f"reglas (de {total_frozen})"}),
            ),
            c.Metric(
                name=f"Tasa de persistencia top-{total_frozen} en test",
                value=persistent_count / total_frozen if total_frozen else 0.0,
                metadata=bundle.test_meta.model_copy(update={"unit": "proporción"}),
            ),
            c.Metric(
                name="Confianza test (Swimsuit + Swimwear bottom → Bikini top)",
                value=bundle.lead_test_confidence,
                metadata=bundle.test_meta.model_copy(update={"unit": "confianza"}),
            ),
            c.Metric(
                name="Lift test (Swimsuit + Swimwear bottom → Bikini top)",
                value=bundle.lead_test_lift,
                metadata=bundle.test_meta.model_copy(update={"unit": "lift"}),
            ),
            c.Metric(
                name="Reglas en ruleset de desarrollo",
                value=float(bundle.n_rules_dev),
                metadata=bundle.dev_rules_meta.model_copy(update={"unit": "reglas"}),
            ),
            c.Metric(
                name="Itemsets frecuentes en desarrollo",
                value=float(bundle.n_itemsets_dev),
                metadata=bundle.dev_itemsets_meta,
            ),
            c.Metric(
                name="Vocabulario de categorías (product_type_name)",
                value=float(len(bundle.vocabulary)),
                metadata=bundle.dev_vocab_meta,
            ),
            c.Metric(
                name=f"Jaccard@20 promedio ({bundle.n_resamples_ok} remuestreos 80%)",
                value=bundle.j20_mean,
                metadata=bundle.stability_meta,
            ),
            c.Metric(
                name=f"Jaccard@50 promedio ({bundle.n_resamples_ok} remuestreos 80%)",
                value=bundle.j50_mean,
                metadata=bundle.stability_meta,
            ),
            c.Metric(
                name=f"Tiempo Apriori ({bundle.apriori_itemsets:,} itemsets)",
                value=bundle.apriori_time,
                metadata=bundle.algo_meta,
            ),
            c.Metric(
                name=f"Tiempo FP-Growth ({bundle.fpgrowth_itemsets:,} itemsets)",
                value=bundle.fpgrowth_time,
                metadata=bundle.algo_meta,
            ),
            *[
                c.Metric(
                    name=f"Sensibilidad {familia}={valor} (reglas)",
                    value=n_val,
                    metadata=bundle.sensitivity_meta,
                )
                for familia, valor, n_val in bundle.sensitivity_metrics
            ],
        ]

        notes = [
            f"Test evaluado sobre {bundle.n_test:,} cestas cliente-día: {persistent_count}/{total_frozen} reglas congeladas persistieron (reglas nuevas en test: {bundle.new_rules_test}).",
            f"Las {bundle.n_rules_dev:,} reglas del ruleset pertenecen a la partición desarrollo (hasta 2020-06-30); no afirmar que todas fueron verificadas en test.",
            "Coocurrencia cliente-día en product_type_name: no expresa causalidad ni recomendación individual por SKU.",
            "Estado oficial semana 12: EVALUACION_INCOMPLETA únicamente para factibilidad por article_id individual (fuera del alcance de la demo).",
        ]

        return c.Scientific[c.Evaluation](
            data=c.Evaluation(metrics=metrics, notes=notes, series=[]),
            metadata=bundle.test_meta,
        )

    async def invoke(self, operation: str, arguments: dict[str, Any]) -> Any:
        if operation == "categorias":
            return self._categories(str(arguments.get("q", "")))
        if operation == "reglas":
            return self._search_rules(arguments)
        if operation == "evaluacion":
            return self._evaluation()
        raise HTTPException(404, "Operación no soportada en md2")


provider = MD2Provider()
