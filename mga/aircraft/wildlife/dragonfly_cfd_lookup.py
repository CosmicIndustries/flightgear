"""Bounded interpolation of the published Aeshna juncea forward-flight CFD table.

This module interpolates published computational balance solutions. It is not
an aerodynamic force model, a measured performance envelope, or a validated
JSBSim flight model. It refuses advance-ratio extrapolation and leaves the
source model's cross-species body-drag proxy explicitly labelled.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import math
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class BalanceEstimate:
    species_id: str
    dataset_id: str
    hindwing_phase_difference_deg: float
    advance_ratio: float
    modeled_forward_flow_speed_mps: float
    downstroke_angle_of_attack_deg: float
    upstroke_angle_of_attack_deg: float
    mean_vertical_force_coefficient_forewing: float
    mean_vertical_force_coefficient_hindwing: float
    mean_thrust_coefficient_forewing: float
    mean_thrust_coefficient_hindwing: float
    mean_vertical_force_coefficient: float
    mean_thrust_coefficient: float
    body_drag_coefficient_proxy: float
    body_drag_coefficient_source_species: str
    target_weight_balance_coefficient: float
    vertical_balance_coefficient_residual: float
    vertical_support_ratio: float
    body_drag_balance_coefficient_residual: float
    body_drag_balance_ratio: float | None
    within_vertical_solver_tolerance: bool
    within_approximate_body_drag_solver_tolerance: bool
    interpolation_fraction: float
    provenance_doi: str
    provenance_url: str
    data_class: str = "published_computational_model_interpolation"


class DragonflyForwardFlightCfdTable:
    """Query the Wang–Sun Aeshna juncea CFD balance cases."""

    def __init__(self, species: dict[str, Any], dataset: dict[str, Any]) -> None:
        if species.get("species_id") != "aeshna_juncea":
            raise ValueError("this table is specific to aeshna_juncea")
        if dataset.get("provenance", {}).get("type") != "published_computational_model_cases":
            raise ValueError("dataset provenance is not a published computational model")
        self.species_id = species["species_id"]
        self.dataset_id = dataset["dataset_id"]
        self._dataset = dataset
        self._phase_cases = sorted({
            float(row["hindwing_phase_difference_deg"])
            for row in dataset["balance_solution_samples"]
        })
        self._advance_ratios = sorted({
            float(row["advance_ratio"])
            for row in dataset["balance_solution_samples"]
        })
        self._flow_speeds = [
            float(value)
            for value in dataset["body_drag_coefficient_table_source"]["forward_flow_speed_mps"]
        ]
        self._drag_coefficients = [
            float(value)
            for value in dataset["body_drag_coefficient_table_source"]["body_drag_coefficient"]
        ]
        self._drag_source_species = dataset["body_drag_coefficient_table_source"]["source_species"]
        self._weight_balance_target = float(dataset["required_weight_balance_coefficient"])
        if not math.isfinite(self._weight_balance_target) or self._weight_balance_target <= 0.0:
            raise ValueError("required weight-balance coefficient must be finite and positive")
        tolerances = dataset.get("iteration_target_tolerances", {})
        self._vertical_tolerance = float(
            tolerances["vertical_force_coefficient_absolute_error_lt"]
        )
        self._drag_tolerance = float(
            tolerances["body_drag_coefficient_absolute_error_approx_lt"]
        )
        if (
            not math.isfinite(self._vertical_tolerance)
            or self._vertical_tolerance <= 0.0
            or not math.isfinite(self._drag_tolerance)
            or self._drag_tolerance <= 0.0
        ):
            raise ValueError("CFD balance iteration tolerances must be finite and positive")
        self._doi = dataset["provenance"].get("doi", "")
        self._url = dataset["provenance"].get("url", "")
        if len(self._flow_speeds) != len(self._advance_ratios):
            raise ValueError("forward-flow speed and advance-ratio grids must have equal lengths")
        if len(self._drag_coefficients) != len(self._flow_speeds):
            raise ValueError("body-drag coefficients and flow-speed grid must have equal lengths")
        if not isinstance(self._drag_source_species, str) or not self._drag_source_species.strip():
            raise ValueError("body-drag proxy source species must be explicitly identified")
        if self._drag_source_species == self.species_id:
            raise ValueError("cross-species drag proxy must not be labelled as Aeshna juncea data")
        for values, label in (
            (self._advance_ratios, "advance ratios"),
            (self._flow_speeds, "forward-flow speeds"),
            (self._drag_coefficients, "body-drag coefficients"),
        ):
            if not values or any(
                not math.isfinite(value) for value in values
            ) or any(values[i] >= values[i + 1] for i in range(len(values) - 1)):
                raise ValueError(f"{label} must be finite and strictly increasing")
        expected_phases = [0.0, 60.0, 90.0, 180.0]
        expected_ratios = [0.0, 0.15, 0.30, 0.45, 0.60, 0.75]
        if self._phase_cases != expected_phases:
            raise ValueError("CFD table must contain all four published hindwing phase cases")
        if self._advance_ratios != expected_ratios:
            raise ValueError("CFD table advance-ratio grid does not match the published cases")
        required_fields = (
            "downstroke_angle_of_attack_deg",
            "upstroke_angle_of_attack_deg",
            "mean_vertical_force_coefficient_forewing",
            "mean_vertical_force_coefficient_hindwing",
            "mean_thrust_coefficient_forewing",
            "mean_thrust_coefficient_hindwing",
            "mean_vertical_force_coefficient",
            "mean_thrust_coefficient",
        )
        for row in dataset["balance_solution_samples"]:
            for field in required_fields:
                if field not in row or not math.isfinite(float(row[field])):
                    raise ValueError(f"CFD balance row missing finite field: {field}")
            vertical_sum = (
                float(row["mean_vertical_force_coefficient_forewing"])
                + float(row["mean_vertical_force_coefficient_hindwing"])
            )
            thrust_sum = (
                float(row["mean_thrust_coefficient_forewing"])
                + float(row["mean_thrust_coefficient_hindwing"])
            )
            if abs(vertical_sum - float(row["mean_vertical_force_coefficient"])) > 0.011:
                raise ValueError("fore/hind vertical coefficients do not reconcile with total")
            if abs(thrust_sum - float(row["mean_thrust_coefficient"])) > 0.0011:
                raise ValueError("fore/hind thrust coefficients do not reconcile with total")
        self._rows: dict[float, list[dict[str, Any]]] = {}
        for row in dataset["balance_solution_samples"]:
            phase = float(row["hindwing_phase_difference_deg"])
            self._rows.setdefault(phase, []).append(row)
        for phase in self._rows:
            self._rows[phase].sort(key=lambda row: float(row["advance_ratio"]))
            ratios = [float(row["advance_ratio"]) for row in self._rows[phase]]
            if ratios != self._advance_ratios:
                raise ValueError(f"phase {phase:g} does not cover the full advance-ratio grid")

    @classmethod
    def from_registry(
        cls,
        registry_path: str | Path,
        *,
        species_id: str = "aeshna_juncea",
        dataset_id: str = "wang_sun_2005_forward_flight_cfd_cases",
    ) -> "DragonflyForwardFlightCfdTable":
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
        return cls(species, dataset)

    @staticmethod
    def _finite(name: str, value: float) -> float:
        if isinstance(value, bool):
            raise ValueError(f"{name} must be numeric, not boolean")
        try:
            result = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{name} must be numeric") from exc
        if not math.isfinite(result):
            raise ValueError(f"{name} must be finite")
        return result

    def _flow_speed_for_advance_ratio(self, advance_ratio: float) -> float:
        if advance_ratio < self._advance_ratios[0] or advance_ratio > self._advance_ratios[-1]:
            raise ValueError("advance_ratio is outside the published CFD table; extrapolation is disabled")
        for index, value in enumerate(self._advance_ratios):
            if math.isclose(advance_ratio, value, rel_tol=0.0, abs_tol=1e-12):
                return self._flow_speeds[index]
        for index in range(len(self._advance_ratios) - 1):
            low, high = self._advance_ratios[index:index + 2]
            if low < advance_ratio < high:
                fraction = (advance_ratio - low) / (high - low)
                return self._flow_speeds[index] + fraction * (
                    self._flow_speeds[index + 1] - self._flow_speeds[index]
                )
        raise ValueError("advance_ratio cannot be bracketed by the CFD table")

    def estimate(
        self,
        *,
        hindwing_phase_difference_deg: float,
        advance_ratio: float,
    ) -> BalanceEstimate:
        phase = self._finite("hindwing_phase_difference_deg", hindwing_phase_difference_deg)
        ratio = self._finite("advance_ratio", advance_ratio)
        if phase not in self._rows:
            raise ValueError(
                "hindwing phase must match a published CFD case: "
                + ", ".join(f"{value:g}" for value in self._phase_cases)
            )
        if ratio < self._advance_ratios[0] or ratio > self._advance_ratios[-1]:
            raise ValueError(
                f"advance_ratio must be in [{self._advance_ratios[0]:g}, "
                f"{self._advance_ratios[-1]:g}]; extrapolation is disabled"
            )

        rows = self._rows[phase]
        lower = rows[0]
        upper = rows[-1]
        for row in rows:
            row_ratio = float(row["advance_ratio"])
            if math.isclose(ratio, row_ratio, rel_tol=0.0, abs_tol=1e-12):
                lower = upper = row
                break
            if row_ratio < ratio:
                lower = row
            if row_ratio > ratio:
                upper = row
                break

        low_ratio = float(lower["advance_ratio"])
        high_ratio = float(upper["advance_ratio"])
        fraction = 0.0 if lower is upper else (ratio - low_ratio) / (high_ratio - low_ratio)

        def interpolate(field: str) -> float:
            a = float(lower[field])
            b = float(upper[field])
            return a + fraction * (b - a)

        speed = self._flow_speed_for_advance_ratio(ratio)
        drag_proxy = self._interpolate_drag(speed)
        vertical_coefficient = interpolate("mean_vertical_force_coefficient")
        thrust_coefficient = interpolate("mean_thrust_coefficient")
        vertical_residual = vertical_coefficient - self._weight_balance_target
        body_drag_residual = thrust_coefficient - drag_proxy
        return BalanceEstimate(
            species_id=self.species_id,
            dataset_id=self.dataset_id,
            hindwing_phase_difference_deg=phase,
            advance_ratio=ratio,
            modeled_forward_flow_speed_mps=speed,
            downstroke_angle_of_attack_deg=interpolate("downstroke_angle_of_attack_deg"),
            upstroke_angle_of_attack_deg=interpolate("upstroke_angle_of_attack_deg"),
            mean_vertical_force_coefficient_forewing=interpolate("mean_vertical_force_coefficient_forewing"),
            mean_vertical_force_coefficient_hindwing=interpolate("mean_vertical_force_coefficient_hindwing"),
            mean_thrust_coefficient_forewing=interpolate("mean_thrust_coefficient_forewing"),
            mean_thrust_coefficient_hindwing=interpolate("mean_thrust_coefficient_hindwing"),
            mean_vertical_force_coefficient=interpolate("mean_vertical_force_coefficient"),
            mean_thrust_coefficient=interpolate("mean_thrust_coefficient"),
            body_drag_coefficient_proxy=drag_proxy,
            body_drag_coefficient_source_species=self._drag_source_species,
            target_weight_balance_coefficient=self._weight_balance_target,
            vertical_balance_coefficient_residual=vertical_residual,
            vertical_support_ratio=vertical_coefficient / self._weight_balance_target,
            body_drag_balance_coefficient_residual=body_drag_residual,
            body_drag_balance_ratio=(
                thrust_coefficient / drag_proxy if drag_proxy > 0.0 else None
            ),
            # The paper describes an absolute vertical-coefficient error <0.05
            # and body-drag-coefficient error around <0.01 as its iteration goals.
            # Preserve these as diagnostics, not as claims of model validity.
            within_vertical_solver_tolerance=abs(vertical_residual) < self._vertical_tolerance,
            within_approximate_body_drag_solver_tolerance=abs(body_drag_residual) < self._drag_tolerance,
            interpolation_fraction=fraction,
            provenance_doi=self._doi,
            provenance_url=self._url,
        )

    def balance_quality_summary(self) -> dict[str, int]:
        """Count source-table cases meeting the paper's iterative balance targets.

        This is a reproducible description of the published table, not a new
        validation metric. A case may miss one target while meeting the other.
        """
        total = 0
        vertical_ok = 0
        drag_ok = 0
        both_ok = 0
        for phase_rows in self._rows.values():
            for row in phase_rows:
                total += 1
                vertical_residual = (
                    float(row["mean_vertical_force_coefficient"])
                    - self._weight_balance_target
                )
                speed = self._flow_speed_for_advance_ratio(float(row["advance_ratio"]))
                drag_target = self._interpolate_drag(speed)
                drag_residual = (
                    float(row["mean_thrust_coefficient"]) - drag_target
                )
                is_vertical_ok = abs(vertical_residual) < self._vertical_tolerance
                is_drag_ok = abs(drag_residual) < self._drag_tolerance
                vertical_ok += int(is_vertical_ok)
                drag_ok += int(is_drag_ok)
                both_ok += int(is_vertical_ok and is_drag_ok)
        return {
            "total_cases": total,
            "within_vertical_solver_tolerance": vertical_ok,
            "within_approximate_body_drag_solver_tolerance": drag_ok,
            "within_both_solver_tolerances": both_ok,
        }

    def _interpolate_drag(self, flow_speed_mps: float) -> float:
        if flow_speed_mps <= self._flow_speeds[0]:
            return self._drag_coefficients[0]
        if flow_speed_mps >= self._flow_speeds[-1]:
            return self._drag_coefficients[-1]
        for index in range(len(self._flow_speeds) - 1):
            low, high = self._flow_speeds[index:index + 2]
            if low <= flow_speed_mps <= high:
                fraction = (flow_speed_mps - low) / (high - low)
                return self._drag_coefficients[index] + fraction * (
                    self._drag_coefficients[index + 1] - self._drag_coefficients[index]
                )
        raise ValueError("flow speed cannot be bracketed by drag table")
