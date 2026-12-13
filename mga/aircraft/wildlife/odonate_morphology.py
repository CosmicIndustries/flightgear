"""Typed loader for explicitly grouped, source-backed odonate morphology samples.

This module converts the Grabow–Rüppell sex-separated Aeshna juncea table to
SI units. It does not infer flight envelopes, blend records from different
papers, or convert morphology into aerodynamic performance.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import math
from pathlib import Path
from typing import Any


_STANDARD_GRAVITY_MPS2 = 9.80665


def _finite_positive(name: str, value: Any) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be numeric, not boolean")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be numeric") from exc
    if not math.isfinite(number) or number <= 0.0:
        raise ValueError(f"{name} must be finite and greater than zero")
    return number


@dataclass(frozen=True)
class OdonateMorphologySample:
    species_id: str
    common_name: str
    dataset_id: str
    sex: str
    sample_size: int
    body_mass_mean_kg: float
    body_mass_sd_kg: float
    total_wing_area_mean_m2: float
    total_wing_area_sd_m2: float
    reported_mass_wing_loading_kg_m2: float
    reported_weight_wing_loading_n_m2: float
    derived_mass_wing_loading_from_rounded_means_kg_m2: float
    derived_weight_wing_loading_from_rounded_means_n_m2: float
    right_forewing_length_mean_m: float
    right_forewing_length_sd_m: float
    aspect_ratio: float
    condition: str
    provenance_url: str
    bibliographic_reference: str


def load_odonate_morphology(
    registry_path: str | Path,
    *,
    species_id: str,
    dataset_id: str,
    sex: str,
) -> OdonateMorphologySample:
    """Load one explicitly sexed sample; refuse ambiguous or mismatched records."""
    if sex not in {"male", "female"}:
        raise ValueError("sex must be exactly 'male' or 'female'")

    with Path(registry_path).open("r", encoding="utf-8") as stream:
        registry = json.load(stream)
    if registry.get("schema_version") != 1:
        raise ValueError("unsupported species registry schema")

    species = next(
        (item for item in registry.get("species", [])
         if item.get("species_id") == species_id),
        None,
    )
    if species is None:
        raise KeyError(f"unknown species_id: {species_id}")

    dataset = next(
        (item for item in species.get("datasets", [])
         if item.get("dataset_id") == dataset_id),
        None,
    )
    if dataset is None:
        raise KeyError(f"unknown dataset_id: {dataset_id}")
    if dataset.get("provenance", {}).get("type") != "published_measurement":
        raise ValueError("morphology must come from a published_measurement dataset")

    measurements = dataset.get("measurements")
    if not isinstance(measurements, dict) or sex not in measurements:
        raise ValueError(f"dataset has no explicit {sex} morphology sample")
    sample = measurements[sex]

    required = (
        "body_mass_mean_mg",
        "body_mass_sd_mg",
        "total_wing_area_mean_cm2",
        "total_wing_area_sd_cm2",
        "mass_wing_loading_mean_mg_per_cm2",
        "right_forewing_length_mean_cm",
        "right_forewing_length_sd_cm",
        "aspect_ratio",
    )
    missing = [field for field in required if field not in sample]
    if missing:
        raise ValueError("morphology dataset missing fields: " + ", ".join(missing))

    sample_sizes = dataset.get("sample_sizes", {})
    sample_size = sample_sizes.get(sex)
    if (
        not isinstance(sample_size, int)
        or isinstance(sample_size, bool)
        or sample_size <= 0
    ):
        raise ValueError(f"dataset has no valid {sex} sample size")

    mass_kg = _finite_positive("body_mass_mean_mg", sample["body_mass_mean_mg"]) * 1e-6
    mass_sd_kg = _finite_positive("body_mass_sd_mg", sample["body_mass_sd_mg"]) * 1e-6
    area_m2 = _finite_positive(
        "total_wing_area_mean_cm2", sample["total_wing_area_mean_cm2"]
    ) * 1e-4
    area_sd_m2 = _finite_positive(
        "total_wing_area_sd_cm2", sample["total_wing_area_sd_cm2"]
    ) * 1e-4
    reported_loading_kg_m2 = _finite_positive(
        "mass_wing_loading_mean_mg_per_cm2",
        sample["mass_wing_loading_mean_mg_per_cm2"],
    ) * 0.01
    forewing_length_m = _finite_positive(
        "right_forewing_length_mean_cm", sample["right_forewing_length_mean_cm"]
    ) * 0.01
    forewing_length_sd_m = _finite_positive(
        "right_forewing_length_sd_cm", sample["right_forewing_length_sd_cm"]
    ) * 0.01
    aspect_ratio = _finite_positive("aspect_ratio", sample["aspect_ratio"])

    derived_loading_kg_m2 = mass_kg / area_m2
    provenance = dataset["provenance"]
    url = provenance.get("url")
    reference = provenance.get("bibliographic_reference")
    if not isinstance(url, str) or not url.strip():
        raise ValueError("morphology source URL is required")
    if not isinstance(reference, str) or not reference.strip():
        raise ValueError("morphology bibliographic reference is required")

    return OdonateMorphologySample(
        species_id=species_id,
        common_name=species.get("common_name", species_id),
        dataset_id=dataset_id,
        sex=sex,
        sample_size=sample_size,
        body_mass_mean_kg=mass_kg,
        body_mass_sd_kg=mass_sd_kg,
        total_wing_area_mean_m2=area_m2,
        total_wing_area_sd_m2=area_sd_m2,
        reported_mass_wing_loading_kg_m2=reported_loading_kg_m2,
        reported_weight_wing_loading_n_m2=(
            reported_loading_kg_m2 * _STANDARD_GRAVITY_MPS2
        ),
        derived_mass_wing_loading_from_rounded_means_kg_m2=derived_loading_kg_m2,
        derived_weight_wing_loading_from_rounded_means_n_m2=(
            derived_loading_kg_m2 * _STANDARD_GRAVITY_MPS2
        ),
        right_forewing_length_mean_m=forewing_length_m,
        right_forewing_length_sd_m=forewing_length_sd_m,
        aspect_ratio=aspect_ratio,
        condition=dataset.get("condition", ""),
        provenance_url=url,
        bibliographic_reference=reference,
    )
