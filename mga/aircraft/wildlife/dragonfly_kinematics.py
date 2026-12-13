"""Combined four-wing dragonfly translation and pitch-flip kinematics.

This composes the source-backed translation oscillator (Wang-Sun Eq. 6 /
Norberg hovering inputs) with the CFD-case-specific pitch reversal profile
(Wang-Sun Eq. 7). It produces kinematic states only: no aerodynamic force,
hinge moment, flexible wing, body dynamics or JSBSim control is calculated.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from wingbeat import WingbeatPose, WingbeatRig
from wing_pitch import WingPitchFlipProfile, WingPitchState


@dataclass(frozen=True)
class DragonflyWingState:
    channel: str
    wing_pair: str
    translation: WingbeatPose
    pitch: WingPitchState


@dataclass(frozen=True)
class DragonflyKinematicFrame:
    species_id: str
    dataset_id: str
    time_seconds: float
    advance_ratio: float
    hindwing_phase_difference_deg: float
    wings: tuple[DragonflyWingState, ...]
    data_class: str = "composed_published_kinematic_and_cfd_model_inputs"


class DragonflyKinematicRig:
    """One coherent four-wing time base driven by a selected CFD balance point."""

    def __init__(
        self,
        translation_rig: WingbeatRig,
        forewing_pitch: WingPitchFlipProfile,
        hindwing_pitch: WingPitchFlipProfile,
    ) -> None:
        if forewing_pitch.wing != "forewing" or hindwing_pitch.wing != "hindwing":
            raise ValueError("pitch profiles must be explicitly tagged forewing and hindwing")
        frequency = translation_rig.channels[0].frequency_hz
        if not (
            abs(forewing_pitch.frequency_hz - frequency) <= 1e-12
            and abs(hindwing_pitch.frequency_hz - frequency) <= 1e-12
        ):
            raise ValueError("translation and pitch profiles must share one wingbeat frequency")
        if (
            abs(forewing_pitch.advance_ratio - hindwing_pitch.advance_ratio) > 1e-12
            or abs(
                forewing_pitch.hindwing_phase_difference_deg
                - hindwing_pitch.hindwing_phase_difference_deg
            ) > 1e-12
        ):
            raise ValueError("forewing and hindwing pitch profiles must use the same CFD case")
        self.translation_rig = translation_rig
        self.forewing_pitch = forewing_pitch
        self.hindwing_pitch = hindwing_pitch

    @classmethod
    def from_cfd_point(
        cls,
        registry_path: str | Path,
        *,
        advance_ratio: float,
        hindwing_phase_difference_deg: float,
    ) -> "DragonflyKinematicRig":
        """Build the four-wing rig from one explicit published CFD grid point."""
        translation = WingbeatRig.from_species_registry(
            registry_path,
            species_id="aeshna_juncea",
            dataset_id="norberg_1975_kinematics_used_by_sun_lan_2004",
            hindwing_lead_phase_override_deg=hindwing_phase_difference_deg,
        )
        fore_pitch = WingPitchFlipProfile.from_cfd_point(
            registry_path,
            advance_ratio=advance_ratio,
            hindwing_phase_difference_deg=hindwing_phase_difference_deg,
            wing="forewing",
        )
        hind_pitch = WingPitchFlipProfile.from_cfd_point(
            registry_path,
            advance_ratio=advance_ratio,
            hindwing_phase_difference_deg=hindwing_phase_difference_deg,
            wing="hindwing",
        )
        return cls(translation, fore_pitch, hind_pitch)

    @property
    def elapsed_seconds(self) -> float:
        return self.translation_rig.elapsed_seconds

    def _frame(self, translations: tuple[WingbeatPose, ...]) -> DragonflyKinematicFrame:
        wings = []
        for pose in translations:
            wing_pair = "forewing" if pose.channel.startswith("fore-") else "hindwing"
            profile = self.forewing_pitch if wing_pair == "forewing" else self.hindwing_pitch
            wings.append(
                DragonflyWingState(
                    channel=pose.channel,
                    wing_pair=wing_pair,
                    translation=pose,
                    pitch=profile.sample(self.elapsed_seconds),
                )
            )
        return DragonflyKinematicFrame(
            species_id="aeshna_juncea",
            dataset_id=self.forewing_pitch.dataset_id,
            time_seconds=self.elapsed_seconds,
            advance_ratio=self.forewing_pitch.advance_ratio,
            hindwing_phase_difference_deg=(
                self.forewing_pitch.hindwing_phase_difference_deg
            ),
            wings=tuple(wings),
        )

    def sample(self) -> DragonflyKinematicFrame:
        """Return all four wing states at the current simulation time."""
        return self._frame(self.translation_rig.sample())

    def advance(self, dt_seconds: float) -> DragonflyKinematicFrame:
        """Advance translation phase and sample pitch on the same time base."""
        translations = self.translation_rig.advance(dt_seconds)
        return self._frame(translations)
