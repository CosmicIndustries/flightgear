#!/usr/bin/env python3
"""Export one cycle of four-wing Aeshna juncea kinematics as JSON.

The output combines the source-backed Eq. (6) translation approximation with
the prescribed Eq. (7) pitch-flip schedule for one published CFD case. It is a
kinematic visualization asset only; it contains no aerodynamic forces,
structural response, body motion or JSBSim integration.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys

from dragonfly_kinematics import DragonflyKinematicRig


def _finite_float(value: str) -> float:
    try:
        result = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be numeric") from exc
    if not math.isfinite(result):
        raise argparse.ArgumentTypeError("must be finite")
    return result


def _positive_float(value: str) -> float:
    result = _finite_float(value)
    if result <= 0.0:
        raise argparse.ArgumentTypeError("must be greater than zero")
    return result


def _phase(value: str) -> float:
    result = _finite_float(value)
    if result not in (0.0, 60.0, 90.0, 180.0):
        raise argparse.ArgumentTypeError("must match a published CFD phase: 0, 60, 90 or 180")
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Export one SYNTHETIC KINEMATIC reference cycle for Aeshna juncea. "
            "This is not an aerodynamic solver or flyable FDM."
        )
    )
    parser.add_argument(
        "--advance-ratio", type=_finite_float, default=0.0,
        help="published Wang-Sun CFD advance ratio J (0 to 0.75)",
    )
    parser.add_argument(
        "--hindwing-phase-deg", type=_phase, default=180.0,
        help="published hindwing lead phase difference (0, 60, 90, 180)",
    )
    parser.add_argument(
        "--frames-per-cycle", type=int, choices=range(36, 1441), default=144,
        help="uniform samples per wingbeat cycle (36 to 1440; default 144)",
    )
    parser.add_argument(
        "--output", type=Path, default=Path("aeshna-juncea-kinematics.json"),
        help="output JSON path",
    )
    return parser


def build_export(
    *,
    registry_path: Path,
    advance_ratio: float,
    hindwing_phase_difference_deg: float,
    frames_per_cycle: int,
) -> dict:
    if not math.isfinite(advance_ratio) or not 0.0 <= advance_ratio <= 0.75:
        raise ValueError("advance_ratio must remain inside the published [0, 0.75] CFD range")
    if hindwing_phase_difference_deg not in (0.0, 60.0, 90.0, 180.0):
        raise ValueError("hindwing phase must match one of the four published CFD cases")
    if (
        not isinstance(frames_per_cycle, int)
        or isinstance(frames_per_cycle, bool)
        or not 36 <= frames_per_cycle <= 1440
    ):
        raise ValueError("frames_per_cycle must be an integer between 36 and 1440")

    rig = DragonflyKinematicRig.from_cfd_point(
        registry_path,
        advance_ratio=advance_ratio,
        hindwing_phase_difference_deg=hindwing_phase_difference_deg,
    )
    period = 1.0 / rig.forewing_pitch.frequency_hz
    dt = period / frames_per_cycle

    frames = []
    for frame_index in range(frames_per_cycle):
        frame = rig.sample()
        frames.append({
            "frame_index": frame_index,
            "time_seconds": frame.time_seconds,
            "wings": [
                {
                    "channel": wing.channel,
                    "wing_pair": wing.wing_pair,
                    "translation": {
                        "phase_deg": wing.translation.phase_deg,
                        "stroke_position_deg": wing.translation.stroke_angle_deg,
                        "stroke_rate_deg_s": wing.translation.stroke_rate_deg_s,
                        "stroke_plane_angle_deg": wing.translation.stroke_plane_angle_deg,
                        "mean_flapping_angle_deg": wing.translation.mean_flapping_angle_deg,
                    },
                    "pitch": {
                        "translation_phase_deg": wing.pitch.translation_phase_deg,
                        "physical_pitch_deg": wing.pitch.physical_pitch_deg,
                        "acute_plane_angle_deg": wing.pitch.acute_plane_angle_deg,
                        "signed_angle_of_attack_deg": wing.pitch.signed_angle_of_attack_deg,
                        "pitch_rate_deg_s": wing.pitch.pitch_rate_deg_s,
                        "stroke_direction": wing.pitch.stroke_direction,
                        "flip_active": wing.pitch.flip_active,
                        "flip_direction": wing.pitch.flip_direction,
                        "flip_progress": wing.pitch.flip_progress,
                        "flip_axis_fraction_from_leading_edge": (
                            wing.pitch.flip_axis_fraction_from_leading_edge
                        ),
                    },
                }
                for wing in frame.wings
            ],
        })
        rig.advance(dt)

    dataset_provenance = {
        "translation": {
            "dataset_id": "norberg_1975_kinematics_used_by_sun_lan_2004",
            "doi": "10.1242/jeb.00969",
            "frequency_hz": rig.forewing_pitch.frequency_hz,
            "stroke_excursion_phi_deg": 69.0,
            "sinusoidal_half_range_deg": 34.5,
        },
        "pitch_flip": {
            "dataset_id": rig.forewing_pitch.dataset_id,
            "doi": rig.forewing_pitch.provenance_doi,
            "url": rig.forewing_pitch.provenance_url,
            "reference_speed_u_mps": rig.forewing_pitch.reference_speed_u_mps,
            "reference_chord_c_m": rig.forewing_pitch.reference_chord_c_m,
            "rotation_duration_delta_tau": rig.forewing_pitch.rotation_duration_delta_tau,
            "flip_axis_fraction_from_leading_edge": (
                rig.forewing_pitch.flip_axis_fraction_from_leading_edge
            ),
            "source_angle_convention": (
                "downstroke alpha=psi; upstroke alpha=180-psi"
            ),
        },
    }
    return {
        "schema_version": 1,
        "data_class": "prescribed_four_wing_kinematics_visualization",
        "species_id": "aeshna_juncea",
        "model_name": "Wang-Sun forward-flight CFD kinematic reference",
        "training_only": True,
        "not_flight_dynamics": True,
        "not_measured_flight_envelope": True,
        "flight_case": {
            "advance_ratio": advance_ratio,
            "hindwing_lead_phase_difference_deg": hindwing_phase_difference_deg,
            "wingbeat_frequency_hz": rig.forewing_pitch.frequency_hz,
            "cycle_period_seconds": period,
            "frames_per_cycle": frames_per_cycle,
            "sample_interval_seconds": dt,
        },
        "provenance": dataset_provenance,
        "limitations": [
            "This is a prescribed kinematic cycle, not a six-degree-of-freedom aircraft model.",
            "No aerodynamic lift, thrust, body drag, hinge moment or body force is calculated.",
            "The Eq. (6) translation is a sinusoidal approximation using a 34.5-degree half-range from a 69-degree stroke excursion.",
            "The Eq. (7) pitch flip uses prescribed CFD input angles and a prescribed model duration/axis; it is not a measured Aeshna juncea pitch time history.",
            "No elastic wing deformation, torsion, pterostigma/inertial passive pitch, or structural dynamics are modeled.",
            "The CFD angle and force tables are model outputs, not an experimentally validated full flight envelope.",
        ],
        "frames": frames,
    }


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    registry_path = Path(__file__).with_name("species-profiles.json")
    try:
        payload = build_export(
            registry_path=registry_path,
            advance_ratio=args.advance_ratio,
            hindwing_phase_difference_deg=args.hindwing_phase_deg,
            frames_per_cycle=args.frames_per_cycle,
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output.with_suffix(args.output.suffix + ".tmp")
        temporary.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        temporary.replace(args.output)
    except (OSError, KeyError, ValueError, TypeError) as exc:
        print(f"kinematics export failed: {exc}", file=sys.stderr)
        return 2

    print("PRESCRIBED KINEMATICS ONLY — NOT FLIGHT DYNAMICS")
    print(f"Species: {payload['species_id']}")
    print(f"Advance ratio: {payload['flight_case']['advance_ratio']:.2f}")
    print(f"Hindwing lead: {payload['flight_case']['hindwing_lead_phase_difference_deg']:.0f}°")
    print(f"Frames: {len(payload['frames'])} at {payload['flight_case']['wingbeat_frequency_hz']:.1f} Hz")
    print(f"Output: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
