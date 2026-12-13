"""Data-driven wingbeat phase generator for wildlife kinematic visualization.

This module outputs wing-angle and angular-rate commands only. It is not an
unsteady aerodynamic model and produces no lift, thrust, or aerodynamic moments.
Profiles are loaded from the source-backed species registry so the measured
condition and provenance remain attached to the selected dataset.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import math
from pathlib import Path
from typing import Mapping


@dataclass(frozen=True)
class WingbeatChannelProfile:
    name: str
    frequency_hz: float
    stroke_half_range_deg: float
    stroke_plane_angle_deg: float
    phase_offset_deg: float = 0.0
    mean_flapping_angle_deg: float = 0.0

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("channel name must be a non-empty string")
        for name in (
            "frequency_hz", "stroke_half_range_deg",
            "stroke_plane_angle_deg", "phase_offset_deg",
            "mean_flapping_angle_deg",
        ):
            value = float(getattr(self, name))
            if not math.isfinite(value):
                raise ValueError(f"{name} must be finite")
            object.__setattr__(self, name, value)
        if self.frequency_hz <= 0.0:
            raise ValueError("frequency_hz must be greater than zero")
        if not 0.0 < self.stroke_half_range_deg <= 180.0:
            raise ValueError("stroke_half_range_deg must be in (0, 180]")
        if not -90.0 <= self.stroke_plane_angle_deg <= 90.0:
            raise ValueError("stroke_plane_angle_deg must be between -90 and 90")
        if not -180.0 <= self.mean_flapping_angle_deg <= 180.0:
            raise ValueError("mean_flapping_angle_deg must be between -180 and 180")


@dataclass(frozen=True)
class WingbeatPose:
    channel: str
    phase_deg: float
    stroke_angle_deg: float
    stroke_rate_deg_s: float
    stroke_plane_angle_deg: float
    mean_flapping_angle_deg: float


class WingbeatRig:
    """Advance multiple independently phased sinusoidal wing-angle channels."""

    def __init__(
        self,
        channels: tuple[WingbeatChannelProfile, ...],
        *,
        initial_phase_deg: float = 0.0,
        metadata: Mapping[str, str] | None = None,
    ) -> None:
        if not channels:
            raise ValueError("at least one wingbeat channel is required")
        names = [channel.name for channel in channels]
        if len(names) != len(set(names)):
            raise ValueError("wingbeat channel names must be unique")
        phase = float(initial_phase_deg)
        if not math.isfinite(phase):
            raise ValueError("initial_phase_deg must be finite")
        self.channels = tuple(channels)
        self.metadata = dict(metadata or {})
        if any(not isinstance(key, str) or not isinstance(value, str)
               for key, value in self.metadata.items()):
            raise ValueError("rig metadata keys and values must be strings")
        self._phase_rad = {
            channel.name: math.radians(phase + channel.phase_offset_deg) % (2.0 * math.pi)
            for channel in self.channels
        }
        self.elapsed_seconds = 0.0

    @classmethod
    def from_species_registry(
        cls,
        registry_path: str | Path,
        *,
        species_id: str,
        dataset_id: str,
        hindwing_lead_phase_override_deg: float | None = None,
    ) -> "WingbeatRig":
        """Create the standard four-wing rig only when the dataset has required values.

        The convention is left/right forewings in phase and left/right hindwings
        offset by the dataset's reported hindwing lead/phase relationship.
        The source dataset condition (e.g. hovering) must be retained by caller.
        """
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
        required = (
            "wingbeat_frequency_hz",
            "stroke_plane_angle_deg",
            "stroke_amplitude_phi_deg",
            "mean_flapping_angle_forewing_deg",
            "mean_flapping_angle_hindwing_deg",
            "hindwing_lead_phase_deg",
        )
        missing = [key for key in required if key not in dataset]
        if missing:
            raise ValueError(
                f"dataset cannot define a four-wing oscillator; missing: {', '.join(missing)}"
            )
        frequency = float(dataset["wingbeat_frequency_hz"])
        # Wang & Sun Eq. (6): U = 2 Phi n r2 and
        # phi_dot = (0.5*pi*U/r2) sin(...). Integrating over phase makes
        # Phi the end-to-end angular excursion per half-stroke, so the
        # sinusoidal position about its mean has half-range Phi/2.
        source_excursion = float(dataset["stroke_amplitude_phi_deg"])
        amplitude = source_excursion / 2.0
        stroke_plane = float(dataset["stroke_plane_angle_deg"])
        fore_mean = float(dataset["mean_flapping_angle_forewing_deg"])
        hind_mean = float(dataset["mean_flapping_angle_hindwing_deg"])
        source_hind_phase = float(dataset["hindwing_lead_phase_deg"])
        if hindwing_lead_phase_override_deg is None:
            hind_phase = source_hind_phase
            hind_phase_source = "published_kinematic_dataset"
        else:
            if isinstance(hindwing_lead_phase_override_deg, bool):
                raise ValueError("hindwing phase override must be numeric, not boolean")
            hind_phase = float(hindwing_lead_phase_override_deg)
            if not math.isfinite(hind_phase):
                raise ValueError("hindwing phase override must be finite")
            hind_phase_source = "caller_selected_CFD_case"
        channels = (
            WingbeatChannelProfile("fore-left", frequency, amplitude, stroke_plane, 0.0, fore_mean),
            WingbeatChannelProfile("fore-right", frequency, amplitude, stroke_plane, 0.0, fore_mean),
            WingbeatChannelProfile("hind-left", frequency, amplitude, stroke_plane, hind_phase, hind_mean),
            WingbeatChannelProfile("hind-right", frequency, amplitude, stroke_plane, hind_phase, hind_mean),
        )
        provenance = dataset.get("provenance", {})
        return cls(
            channels,
            metadata={
                "species_id": species_id,
                "dataset_id": dataset_id,
                "condition": str(dataset.get("condition", "")),
                "provenance_url": str(provenance.get("url", "")),
                "provenance_doi": str(provenance.get("doi", "")),
                "animation_parameter_source": "published_kinematic_dataset",
                "stroke_amplitude_source": "Norberg 1975 measured hovering kinematics",
                "source_stroke_excursion_phi_deg": str(source_excursion),
                "derived_sinusoidal_half_range_deg": str(amplitude),
                "stroke_position_model": "mean_angle - (Phi/2)*cos(2*pi*n*t + phase)",
                "forewing_mean_flapping_angle_deg": str(fore_mean),
                "hindwing_mean_flapping_angle_deg": str(hind_mean),
                "source_hindwing_lead_phase_deg": str(source_hind_phase),
                "effective_hindwing_lead_phase_deg": str(hind_phase),
                "hindwing_phase_source": hind_phase_source,
                "wing_motion_model": "symmetric sinusoidal angle approximation; no pitch-flip aerodynamics",
            },
        )

    @classmethod
    def from_single_pair_frequency_dataset(
        cls,
        registry_path: str | Path,
        *,
        species_id: str,
        dataset_id: str,
        visual_half_range_deg: float,
        visual_stroke_plane_angle_deg: float,
    ) -> "WingbeatRig":
        """Build a two-wing visualization using only a published frequency.

        Sinusoidal half-range and stroke-plane angle are explicit visualization
        parameters supplied by the caller because the selected dataset does
        not report them. They must not be treated as measured species values.
        """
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
        if "wingbeat_frequency_mean_hz" in dataset:
            frequency = float(dataset["wingbeat_frequency_mean_hz"])
        elif "wingbeat_frequency_hz" in dataset:
            frequency = float(dataset["wingbeat_frequency_hz"])
        else:
            raise ValueError("dataset does not contain a published wingbeat frequency")
        amplitude = float(visual_half_range_deg)
        stroke_plane = float(visual_stroke_plane_angle_deg)
        # WingbeatChannelProfile validates finite frequency, amplitude and plane.
        channels = (
            WingbeatChannelProfile("left", frequency, amplitude, stroke_plane, 0.0),
            WingbeatChannelProfile("right", frequency, amplitude, stroke_plane, 0.0),
        )
        provenance = dataset.get("provenance", {})
        return cls(
            channels,
            metadata={
                "species_id": species_id,
                "dataset_id": dataset_id,
                "condition": str(dataset.get("condition", "")),
                "provenance_url": str(provenance.get("url", "")),
                "provenance_doi": str(provenance.get("doi", "")),
                "animation_parameter_source": "caller_configured_visual_parameters",
                "visual_half_range_deg": str(amplitude),
                "visual_stroke_plane_angle_deg": str(stroke_plane),
            },
        )

    def sample(self) -> tuple[WingbeatPose, ...]:
        """Return the instantaneous sinusoidal pose without advancing phase."""
        poses = []
        for channel in self.channels:
            phase = self._phase_rad[channel.name]
            amplitude = channel.stroke_half_range_deg
            omega = 2.0 * math.pi * channel.frequency_hz
            poses.append(
                WingbeatPose(
                    channel=channel.name,
                    phase_deg=math.degrees(phase) % 360.0,
                    stroke_angle_deg=(
                        channel.mean_flapping_angle_deg - amplitude * math.cos(phase)
                    ),
                    stroke_rate_deg_s=amplitude * omega * math.sin(phase),
                    stroke_plane_angle_deg=channel.stroke_plane_angle_deg,
                    mean_flapping_angle_deg=channel.mean_flapping_angle_deg,
                )
            )
        return tuple(poses)

    def advance(self, dt_seconds: float) -> tuple[WingbeatPose, ...]:
        """Advance oscillator phases; reject large frames to preserve phase resolution."""
        dt = float(dt_seconds)
        if not math.isfinite(dt) or dt <= 0.0:
            raise ValueError("dt_seconds must be finite and greater than zero")
        if dt > 0.05:
            raise ValueError("dt_seconds must not exceed 0.05 s; substep large frames")
        for channel in self.channels:
            omega = 2.0 * math.pi * channel.frequency_hz
            self._phase_rad[channel.name] = (
                self._phase_rad[channel.name] + omega * dt
            ) % (2.0 * math.pi)
        self.elapsed_seconds += dt
        return self.sample()
