"""Pitch-flip kinematics for the Aeshna juncea CFD reference model.

The model uses the smooth reversal-rate pulse in Wang & Sun (2005), Eq. (7).
The tabulated alpha_d/alpha_u values are acute geometric angles of attack;
the physical chord-pitch coordinate is mapped as psi_d=alpha_d and
psi_u=180-alpha_u. This avoids treating acute attack angles as the actual
chord orientation endpoints.

This is a kinematic schedule only. It does not calculate hinge moments,
elastic twist, passive pitch, aerodynamic forces, lift, thrust or a flyable FDM.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import math
from pathlib import Path
from typing import Any

from dragonfly_cfd_lookup import DragonflyForwardFlightCfdTable


@dataclass(frozen=True)
class WingPitchState:
    time_seconds: float
    translation_phase_deg: float
    physical_pitch_deg: float
    acute_plane_angle_deg: float
    signed_angle_of_attack_deg: float
    pitch_rate_deg_s: float
    stroke_direction: str
    flip_active: bool
    flip_direction: str | None
    flip_progress: float | None
    flip_axis_fraction_from_leading_edge: float


@dataclass(frozen=True)
class WingPitchFlipProfile:
    """One wing's Eq. (7) rotation schedule for a selected CFD table point."""

    species_id: str
    dataset_id: str
    wing: str
    frequency_hz: float
    alpha_downstroke_deg: float
    alpha_upstroke_deg: float
    reference_speed_u_mps: float
    reference_chord_c_m: float
    rotation_duration_delta_tau: float
    flip_axis_fraction_from_leading_edge: float
    translation_phase_offset_deg: float
    advance_ratio: float
    hindwing_phase_difference_deg: float
    provenance_doi: str
    provenance_url: str
    data_class: str = "published_computational_model_kinematic_interpolation"

    def __post_init__(self) -> None:
        if self.species_id != "aeshna_juncea":
            raise ValueError("Eq. (7) reference profile is scoped to aeshna_juncea")
        if self.wing not in {"forewing", "hindwing"}:
            raise ValueError("wing must be 'forewing' or 'hindwing'")
        numeric = (
            "frequency_hz",
            "alpha_downstroke_deg",
            "alpha_upstroke_deg",
            "reference_speed_u_mps",
            "reference_chord_c_m",
            "rotation_duration_delta_tau",
            "flip_axis_fraction_from_leading_edge",
            "translation_phase_offset_deg",
            "advance_ratio",
            "hindwing_phase_difference_deg",
        )
        for name in numeric:
            value = getattr(self, name)
            if isinstance(value, bool):
                raise ValueError(f"{name} must be numeric, not boolean")
            try:
                parsed = float(value)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"{name} must be numeric") from exc
            if not math.isfinite(parsed):
                raise ValueError(f"{name} must be finite")
            object.__setattr__(self, name, parsed)

        if self.frequency_hz <= 0.0:
            raise ValueError("frequency_hz must be positive")
        if not 0.0 < self.alpha_downstroke_deg < 90.0:
            raise ValueError("alpha_downstroke_deg must be an acute angle in (0, 90)")
        if not 0.0 < self.alpha_upstroke_deg < 90.0:
            raise ValueError("alpha_upstroke_deg must be an acute angle in (0, 90)")
        if self.alpha_downstroke_deg + self.alpha_upstroke_deg >= 180.0:
            raise ValueError("physical pitch excursion must be positive")
        if self.reference_speed_u_mps <= 0.0:
            raise ValueError("reference_speed_u_mps must be positive")
        if self.reference_chord_c_m <= 0.0:
            raise ValueError("reference_chord_c_m must be positive")
        if self.rotation_duration_delta_tau <= 0.0:
            raise ValueError("rotation_duration_delta_tau must be positive")
        if not 0.0 <= self.flip_axis_fraction_from_leading_edge <= 1.0:
            raise ValueError("flip axis fraction must be between 0 and 1")
        if not 0.0 <= self.advance_ratio <= 0.75:
            raise ValueError("advance_ratio must remain within the published CFD range")
        if self.rotation_duration_seconds >= 0.5 / self.frequency_hz:
            raise ValueError("rotation windows overlap; model requires duration < half a stroke")

    @property
    def cycle_period_seconds(self) -> float:
        return 1.0 / self.frequency_hz

    @property
    def rotation_duration_seconds(self) -> float:
        """Dimensional duration from tau=tU/c and the model's delta-tau."""
        return self.rotation_duration_delta_tau * self.reference_chord_c_m / self.reference_speed_u_mps

    @property
    def downstroke_pitch_deg(self) -> float:
        """Physical chord pitch on downstroke: alpha=psi."""
        return self.alpha_downstroke_deg

    @property
    def upstroke_pitch_deg(self) -> float:
        """Physical chord pitch on upstroke: alpha=180-psi."""
        return 180.0 - self.alpha_upstroke_deg

    @property
    def physical_pitch_excursion_deg(self) -> float:
        return self.upstroke_pitch_deg - self.downstroke_pitch_deg

    @property
    def peak_pitch_rate_deg_s(self) -> float:
        """Eq. (7) peak of the smooth pulse: 2*|delta psi|/rotation duration."""
        return 2.0 * abs(self.physical_pitch_excursion_deg) / self.rotation_duration_seconds

    @classmethod
    def from_cfd_point(
        cls,
        registry_path: str | Path,
        *,
        advance_ratio: float,
        hindwing_phase_difference_deg: float,
        wing: str,
    ) -> "WingPitchFlipProfile":
        """Use one published CFD balance point and the paper's model kinematics.

        The forewing uses zero translation phase. The hindwing uses the
        published hindwing lead relative to the forewing. No AoA or pitch
        values are invented when the selected CFD table point is unavailable.
        """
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
            raise KeyError("Aeshna juncea Wang-Sun CFD dataset is missing")

        pitch_model = dataset.get("pitch_flip_kinematics")
        if not isinstance(pitch_model, dict):
            raise ValueError("CFD dataset is missing its sourced pitch-flip parameters")
        provenance = pitch_model.get("provenance", {})
        if provenance.get("doi") != "10.1242/jeb.01852":
            raise ValueError("pitch-flip parameters do not identify Wang and Sun (2005)")
        frequency_provenance = pitch_model.get("frequency_provenance", {})
        if frequency_provenance.get("type") != "published_measurement_reused_as_model_input":
            raise ValueError("pitch-flip frequency must retain its measurement provenance")
        if frequency_provenance.get("source_dataset_id") != "norberg_1975_kinematics_used_by_sun_lan_2004":
            raise ValueError("pitch-flip frequency must point to the Norberg kinematics dataset")
        frequency_hz = float(pitch_model["wingbeat_frequency_hz"])
        source_frequency_hz = float(frequency_provenance.get("source_value_hz", float("nan")))
        if (
            not math.isfinite(frequency_hz)
            or not math.isfinite(source_frequency_hz)
            or not math.isclose(frequency_hz, source_frequency_hz, rel_tol=0.0, abs_tol=1e-12)
        ):
            raise ValueError("pitch-flip frequency and cited Norberg measurement disagree")

        table = DragonflyForwardFlightCfdTable.from_registry(registry_path)
        estimate = table.estimate(
            advance_ratio=advance_ratio,
            hindwing_phase_difference_deg=hindwing_phase_difference_deg,
        )
        if wing not in {"forewing", "hindwing"}:
            raise ValueError("wing must be 'forewing' or 'hindwing'")
        phase_offset = 0.0 if wing == "forewing" else estimate.hindwing_phase_difference_deg

        return cls(
            species_id=estimate.species_id,
            dataset_id=estimate.dataset_id,
            wing=wing,
            frequency_hz=frequency_hz,
            alpha_downstroke_deg=estimate.downstroke_angle_of_attack_deg,
            alpha_upstroke_deg=estimate.upstroke_angle_of_attack_deg,
            reference_speed_u_mps=pitch_model["reference_speed_u_mps"],
            reference_chord_c_m=pitch_model["reference_chord_c_m"],
            rotation_duration_delta_tau=pitch_model["rotation_duration_delta_tau"],
            flip_axis_fraction_from_leading_edge=pitch_model["flip_axis_chord_fraction_from_leading_edge"],
            translation_phase_offset_deg=phase_offset,
            advance_ratio=estimate.advance_ratio,
            hindwing_phase_difference_deg=estimate.hindwing_phase_difference_deg,
            provenance_doi=provenance["doi"],
            provenance_url=provenance["url"],
        )

    @staticmethod
    def _smooth_progress(progress: float) -> tuple[float, float]:
        """Integral of the half-cosine Eq. (7) angular-rate pulse.

        Returns normalized angular displacement F(s) and rate multiplier
        1-cos(2*pi*s), where s ranges from zero to one.
        """
        displacement = progress - math.sin(2.0 * math.pi * progress) / (2.0 * math.pi)
        rate_multiplier = 1.0 - math.cos(2.0 * math.pi * progress)
        return displacement, rate_multiplier

    def _transition(
        self,
        progress: float,
        *,
        start_pitch_deg: float,
        end_pitch_deg: float,
        time_seconds: float,
        phase_deg: float,
        direction: str,
    ) -> WingPitchState:
        displacement, rate_multiplier = self._smooth_progress(progress)
        delta_pitch = end_pitch_deg - start_pitch_deg
        duration = self.rotation_duration_seconds
        pitch = start_pitch_deg + delta_pitch * displacement
        rate = (delta_pitch / duration) * rate_multiplier
        # The acute plane angle is distinct from the signed angle of attack.
        acute_plane_angle = min(pitch, 180.0 - pitch)
        # Stroke direction changes at the center of the flip window,
        # where the wing crosses the stroke reversal.
        # Floating-point construction of an exact reversal time can produce
        # progress=0.4999999999999999. Treat a tiny neighborhood of the
        # mathematical midpoint consistently as the post-reversal stroke.
        midpoint_reached = progress >= 0.5 - 1e-12
        if direction == "up_to_down":
            stroke_direction = "downstroke" if midpoint_reached else "upstroke"
        else:
            stroke_direction = "upstroke" if midpoint_reached else "downstroke"
        signed_attack_angle = (
            pitch if stroke_direction == "downstroke" else 180.0 - pitch
        )
        return WingPitchState(
            time_seconds=time_seconds,
            translation_phase_deg=phase_deg,
            physical_pitch_deg=pitch,
            acute_plane_angle_deg=acute_plane_angle,
            signed_angle_of_attack_deg=signed_attack_angle,
            pitch_rate_deg_s=rate,
            stroke_direction=stroke_direction,
            flip_active=True,
            flip_direction=direction,
            flip_progress=progress,
            flip_axis_fraction_from_leading_edge=self.flip_axis_fraction_from_leading_edge,
        )

    def sample(self, time_seconds: float) -> WingPitchState:
        """Sample pitch and AoA over one periodic wingbeat.

        Rotation windows are centered on each stroke reversal. Eq. (7) shapes
        the physical chord-pitch rate; the geometric acute attack angle follows
        from the downstroke/upstroke angle convention.
        """
        if isinstance(time_seconds, bool):
            raise ValueError("time_seconds must be numeric, not boolean")
        try:
            time_value = float(time_seconds)
        except (TypeError, ValueError) as exc:
            raise ValueError("time_seconds must be numeric") from exc
        if not math.isfinite(time_value):
            raise ValueError("time_seconds must be finite")

        period = self.cycle_period_seconds
        effective_time = (
            time_value + self.translation_phase_offset_deg / (360.0 * self.frequency_hz)
        ) % period
        duration = self.rotation_duration_seconds
        half_duration = 0.5 * duration
        half_period = 0.5 * period
        phase_deg = ((effective_time / period) * 360.0) % 360.0

        # Upstroke -> downstroke reversal centered at cycle phase 0 / 360.
        if effective_time <= half_duration:
            progress = 0.5 + effective_time / duration
            return self._transition(
                progress,
                start_pitch_deg=self.upstroke_pitch_deg,
                end_pitch_deg=self.downstroke_pitch_deg,
                time_seconds=time_value,
                phase_deg=phase_deg,
                direction="up_to_down",
            )
        if effective_time >= period - half_duration:
            progress = (effective_time - (period - half_duration)) / duration
            return self._transition(
                progress,
                start_pitch_deg=self.upstroke_pitch_deg,
                end_pitch_deg=self.downstroke_pitch_deg,
                time_seconds=time_value,
                phase_deg=phase_deg,
                direction="up_to_down",
            )

        # Downstroke -> upstroke reversal centered at half a cycle.
        if half_period - half_duration <= effective_time <= half_period + half_duration:
            progress = (effective_time - (half_period - half_duration)) / duration
            return self._transition(
                progress,
                start_pitch_deg=self.downstroke_pitch_deg,
                end_pitch_deg=self.upstroke_pitch_deg,
                time_seconds=time_value,
                phase_deg=phase_deg,
                direction="down_to_up",
            )

        if effective_time < half_period:
            pitch = self.downstroke_pitch_deg
            mode = "downstroke"
        else:
            pitch = self.upstroke_pitch_deg
            mode = "upstroke"
        return WingPitchState(
            time_seconds=time_value,
            translation_phase_deg=phase_deg,
            physical_pitch_deg=pitch,
            acute_plane_angle_deg=min(pitch, 180.0 - pitch),
            signed_angle_of_attack_deg=(
                self.alpha_downstroke_deg if mode == "downstroke"
                else self.alpha_upstroke_deg
            ),
            pitch_rate_deg_s=0.0,
            stroke_direction=mode,
            flip_active=False,
            flip_direction=None,
            flip_progress=None,
            flip_axis_fraction_from_leading_edge=self.flip_axis_fraction_from_leading_edge,
        )
