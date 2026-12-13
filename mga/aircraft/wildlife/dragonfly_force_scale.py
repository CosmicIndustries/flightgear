"""Dimensional scale for the published Wang-Sun dragonfly CFD coefficients.

The API requires an explicit air density and uses the paper's documented
reference velocity and fixed one-forewing-plus-one-hindwing coefficient area.
It converts mean coefficients into force units on that published normalization
basis. It deliberately does not permit an area override, because doing so
without rebasing the coefficients would corrupt the dimensional force. It does
NOT reconstruct time-resolved aerodynamic loads or claim whole-animal forces.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import math
from pathlib import Path
from typing import Any

from dragonfly_cfd_lookup import BalanceEstimate, DragonflyForwardFlightCfdTable


@dataclass(frozen=True)
class DimensionalCFDForces:
    species_id: str
    dataset_id: str
    advance_ratio: float
    hindwing_phase_difference_deg: float
    modeled_forward_flow_speed_mps: float
    air_density_kg_m3: float
    reference_velocity_u_mps: float
    reference_area_s_f_plus_s_h_m2: float
    reference_area_source: str
    dynamic_pressure_pa: float
    force_scale_n_per_coefficient: float
    forewing_vertical_force_n: float
    hindwing_vertical_force_n: float
    combined_fore_hind_vertical_force_on_paper_basis_n: float
    forewing_thrust_force_n: float
    hindwing_thrust_force_n: float
    combined_fore_hind_thrust_force_on_paper_basis_n: float
    body_drag_proxy_force_n: float
    target_vertical_support_force_on_paper_basis_n: float
    norberg_reference_mass_kg: float
    norberg_reference_weight_n: float
    norberg_half_body_weight_n: float
    paper_target_minus_norberg_full_weight_n: float
    paper_target_to_norberg_full_weight_ratio: float
    air_density_required_to_reconcile_paper_target_with_norberg_full_mass_kg_m3: float
    paper_target_matches_norberg_full_weight_within_5_percent: bool
    paper_target_minus_norberg_half_weight_n: float
    paper_target_to_norberg_half_weight_ratio: float
    air_density_required_to_reconcile_paper_target_with_norberg_half_mass_kg_m3: float
    paper_target_matches_norberg_half_weight_within_5_percent: bool
    symmetry_mass_domain_note: str
    norberg_mass_source_dataset_id: str
    norberg_mass_source_url: str
    vertical_balance_residual_on_paper_basis_n: float
    thrust_minus_body_drag_proxy_residual_on_paper_basis_n: float
    body_drag_source_species: str
    symmetry_factor_applied: float
    symmetry_note: str
    data_class: str = "dimensionalized_published_mean_cfd_coefficients"


def _positive_finite(name: str, value: Any) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be numeric, not boolean")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be numeric") from exc
    if not math.isfinite(number) or number <= 0.0:
        raise ValueError(f"{name} must be finite and greater than zero")
    return number


class DragonflyCFDForceScale:
    """Convert mean CFD force coefficients into N using explicit fluid density."""

    def __init__(
        self,
        *,
        air_density_kg_m3: float,
        registry_path: str | Path,
    ) -> None:
        self.air_density = _positive_finite("air_density_kg_m3", air_density_kg_m3)

        with Path(registry_path).open("r", encoding="utf-8") as stream:
            registry = json.load(stream)
        if registry.get("schema_version") != 1:
            raise ValueError("unsupported species registry schema")
        species = next(
            (item for item in registry.get("species", [])
             if item.get("species_id") == "aeshna_juncea"),
            None,
        )
        if species is None:
            raise KeyError("species registry has no aeshna_juncea record")
        dataset = next(
            (item for item in species.get("datasets", [])
             if item.get("dataset_id") == "wang_sun_2005_forward_flight_cfd_cases"),
            None,
        )
        if dataset is None:
            raise KeyError("Wang-Sun CFD dataset is missing")
        basis = dataset.get("dimensional_reference_basis")
        if not isinstance(basis, dict):
            raise ValueError("CFD dataset is missing dimensional reference basis")
        if basis.get("coefficient_normalization") != "0.5 * rho * U^2 * (S_f + S_h)":
            raise ValueError("unexpected CFD coefficient normalization")

        self.reference_velocity = _positive_finite(
            "reference_velocity_u_mps", basis["reference_velocity_u_mps"]
        )
        self.reference_area = _positive_finite(
            "combined_reference_area_s_f_plus_s_h_m2",
            basis["combined_reference_area_s_f_plus_s_h_m2"],
        )
        self.reference_area_source = (
            "Wang and Sun (2005) CFD model geometry: S_f=3.81 cm^2, "
            "S_h=5.26 cm^2, one forewing plus one hindwing; fixed coefficient basis"
        )
        norberg = next(
            (item for item in species.get("datasets", [])
             if item.get("dataset_id") == "norberg_1975_kinematics_used_by_sun_lan_2004"),
            None,
        )
        if norberg is None:
            raise KeyError("Norberg Aeshna juncea mass/kinematics dataset is missing")
        self.reference_mass_kg = _positive_finite(
            "Norberg reference mass", norberg["sample_mass_kg"]
        )
        self.mass_source_dataset_id = norberg["dataset_id"]
        self.mass_source_url = norberg["provenance"]["url"]

        # This follows the coefficient normalization literally. No factor of
        # two is inserted for the mirrored half-domain; see symmetry_note.
        self.dynamic_pressure = 0.5 * self.air_density * self.reference_velocity ** 2
        self.force_scale = self.dynamic_pressure * self.reference_area
        self.symmetry_note = str(basis["symmetry_treatment"])

    def dimensionalize(self, estimate: BalanceEstimate) -> DimensionalCFDForces:
        if estimate.species_id != "aeshna_juncea":
            raise ValueError("only the Aeshna juncea Wang-Sun coefficient table is supported")
        scale = self.force_scale
        return DimensionalCFDForces(
            species_id=estimate.species_id,
            dataset_id=estimate.dataset_id,
            advance_ratio=estimate.advance_ratio,
            hindwing_phase_difference_deg=estimate.hindwing_phase_difference_deg,
            modeled_forward_flow_speed_mps=estimate.modeled_forward_flow_speed_mps,
            air_density_kg_m3=self.air_density,
            reference_velocity_u_mps=self.reference_velocity,
            reference_area_s_f_plus_s_h_m2=self.reference_area,
            reference_area_source=self.reference_area_source,
            dynamic_pressure_pa=self.dynamic_pressure,
            force_scale_n_per_coefficient=scale,
            forewing_vertical_force_n=(
                estimate.mean_vertical_force_coefficient_forewing * scale
            ),
            hindwing_vertical_force_n=(
                estimate.mean_vertical_force_coefficient_hindwing * scale
            ),
            combined_fore_hind_vertical_force_on_paper_basis_n=estimate.mean_vertical_force_coefficient * scale,
            forewing_thrust_force_n=estimate.mean_thrust_coefficient_forewing * scale,
            hindwing_thrust_force_n=estimate.mean_thrust_coefficient_hindwing * scale,
            combined_fore_hind_thrust_force_on_paper_basis_n=estimate.mean_thrust_coefficient * scale,
            body_drag_proxy_force_n=estimate.body_drag_coefficient_proxy * scale,
            target_vertical_support_force_on_paper_basis_n=(
                estimate.target_weight_balance_coefficient * scale
            ),
            norberg_reference_mass_kg=self.reference_mass_kg,
            norberg_reference_weight_n=self.reference_mass_kg * 9.80665,
            norberg_half_body_weight_n=0.5 * self.reference_mass_kg * 9.80665,
            paper_target_minus_norberg_full_weight_n=(
                estimate.target_weight_balance_coefficient * scale
                - self.reference_mass_kg * 9.80665
            ),
            paper_target_to_norberg_full_weight_ratio=(
                estimate.target_weight_balance_coefficient * scale
                / (self.reference_mass_kg * 9.80665)
            ),
            air_density_required_to_reconcile_paper_target_with_norberg_full_mass_kg_m3=(
                self.reference_mass_kg * 9.80665
                / (
                    0.5
                    * self.reference_velocity ** 2
                    * self.reference_area
                    * estimate.target_weight_balance_coefficient
                )
            ),
            paper_target_matches_norberg_full_weight_within_5_percent=(
                abs(
                    estimate.target_weight_balance_coefficient * scale
                    - self.reference_mass_kg * 9.80665
                ) / (self.reference_mass_kg * 9.80665) <= 0.05
            ),
            paper_target_minus_norberg_half_weight_n=(
                estimate.target_weight_balance_coefficient * scale
                - 0.5 * self.reference_mass_kg * 9.80665
            ),
            paper_target_to_norberg_half_weight_ratio=(
                estimate.target_weight_balance_coefficient * scale
                / (0.5 * self.reference_mass_kg * 9.80665)
            ),
            air_density_required_to_reconcile_paper_target_with_norberg_half_mass_kg_m3=(
                0.5 * self.reference_mass_kg * 9.80665
                / (
                    0.5
                    * self.reference_velocity ** 2
                    * self.reference_area
                    * estimate.target_weight_balance_coefficient
                )
            ),
            paper_target_matches_norberg_half_weight_within_5_percent=(
                abs(
                    estimate.target_weight_balance_coefficient * scale
                    - 0.5 * self.reference_mass_kg * 9.80665
                ) / (0.5 * self.reference_mass_kg * 9.80665) <= 0.05
            ),
            symmetry_mass_domain_note=(
                "Only the right side of the plane of symmetry is computed. "
                "The paper does not explicitly state whether the integrated force "
                "coefficients or the support-weight target are postprocessed to a "
                "whole-animal value. Both half-mass and full-mass comparisons are "
                "exposed; no symmetry multiplier is applied."
            ),
            norberg_mass_source_dataset_id=self.mass_source_dataset_id,
            norberg_mass_source_url=self.mass_source_url,
            vertical_balance_residual_on_paper_basis_n=(
                estimate.vertical_balance_coefficient_residual * scale
            ),
            thrust_minus_body_drag_proxy_residual_on_paper_basis_n=(
                estimate.body_drag_balance_coefficient_residual * scale
            ),
            body_drag_source_species=estimate.body_drag_coefficient_source_species,
            symmetry_factor_applied=1.0,
            symmetry_note=self.symmetry_note,
        )


def dimensionalize_cfd_point(
    registry_path: str | Path,
    *,
    air_density_kg_m3: float,
    advance_ratio: float,
    hindwing_phase_difference_deg: float,
) -> DimensionalCFDForces:
    """Convenience function for one published CFD table point."""
    table = DragonflyForwardFlightCfdTable.from_registry(registry_path)
    estimate = table.estimate(
        advance_ratio=advance_ratio,
        hindwing_phase_difference_deg=hindwing_phase_difference_deg,
    )
    scaler = DragonflyCFDForceScale(
        air_density_kg_m3=air_density_kg_m3,
        registry_path=registry_path,
    )
    return scaler.dimensionalize(estimate)
