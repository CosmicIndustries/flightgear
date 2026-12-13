#!/usr/bin/env python3
"""Tests for the explicitly parameterized quasi-steady flapping-aero baseline."""
import math
import unittest

from pathlib import Path

from dragonfly_kinematics import DragonflyKinematicRig
from flapping_aero import (
    KinematicWingInput,
    QuasiSteadyFlappingAero,
    WingSection,
    wing_input_from_kinematic_state,
)

REGISTRY = Path(__file__).with_name('species-profiles.json')

SECTION = WingSection(
    radius_m=0.02,
    chord_m=0.008,
    span_width_m=0.01,
    cl_alpha_per_rad=4.5,
    cl_max=1.2,
    cd0=0.04,
    induced_drag_factor=0.08,
    cm_ac=-0.02,
)


def wing(
    wing_id="fore",
    *,
    stroke_angle=0.0,
    stroke_rate=0.0,
    pitch_angle=10.0,
    pitch_rate=0.0,
):
    return KinematicWingInput(
        wing_id=wing_id,
        hinge_position_body_m=(0.0, 0.0, 0.0),
        span_axis_body=(0.0, 1.0, 0.0),
        stroke_axis_body=(1.0, 0.0, 0.0),
        chord_axis_body=(1.0, 0.0, 0.0),
        normal_axis_body=(0.0, 0.0, 1.0),
        stroke_angle_deg=stroke_angle,
        stroke_rate_deg_s=stroke_rate,
        pitch_angle_deg=pitch_angle,
        pitch_rate_deg_s=pitch_rate,
        sections=(SECTION,),
    )


class FlappingAeroTests(unittest.TestCase):
    def setUp(self):
        self.model = QuasiSteadyFlappingAero(air_density_kg_m3=1.2)

    def test_body_forward_flow_and_positive_incidence_produce_positive_lift(self):
        result = self.model.evaluate(
            [wing()], body_velocity_body_mps=(10.0, 0.0, 0.0)
        )
        self.assertGreater(result.force_body_n[2], 0.0)
        self.assertGreater(result.wings[0].sections[0].lift_coefficient, 0.0)
        self.assertGreater(result.wings[0].sections[0].drag_coefficient, 0.0)
        self.assertEqual(result.model_class, "quasi_steady_blade_element_engineering_baseline")

    def test_wing_stroke_rate_changes_local_relative_flow_and_load(self):
        stationary = self.model.evaluate(
            [wing(stroke_rate=0.0)], body_velocity_body_mps=(10.0, 0.0, 0.0)
        )
        moving = self.model.evaluate(
            [wing(stroke_rate=1800.0)], body_velocity_body_mps=(10.0, 0.0, 0.0)
        )
        self.assertNotAlmostEqual(
            stationary.wings[0].sections[0].relative_speed_mps,
            moving.wings[0].sections[0].relative_speed_mps,
        )

    def test_pitch_rate_changes_local_flow_and_instantaneous_moment(self):
        stationary = self.model.evaluate(
            [wing(pitch_rate=0.0)], body_velocity_body_mps=(10.0, 0.0, 0.0)
        )
        moving = self.model.evaluate(
            [wing(pitch_rate=5000.0)], body_velocity_body_mps=(10.0, 0.0, 0.0)
        )
        self.assertNotAlmostEqual(
            stationary.wings[0].sections[0].relative_speed_mps,
            moving.wings[0].sections[0].relative_speed_mps,
        )
        self.assertNotEqual(stationary.moment_body_nm, moving.moment_body_nm)

    def test_wing_position_changes_body_moment_arm(self):
        near = wing()
        far = KinematicWingInput(
            wing_id="far",
            hinge_position_body_m=(0.0, 0.5, 0.0),
            span_axis_body=(0.0, 1.0, 0.0),
            stroke_axis_body=(1.0, 0.0, 0.0),
            chord_axis_body=(1.0, 0.0, 0.0),
            normal_axis_body=(0.0, 0.0, 1.0),
            stroke_angle_deg=0.0,
            stroke_rate_deg_s=0.0,
            pitch_angle_deg=10.0,
            pitch_rate_deg_s=0.0,
            sections=(SECTION,),
        )
        a = self.model.evaluate([near], body_velocity_body_mps=(10, 0, 0))
        b = self.model.evaluate([far], body_velocity_body_mps=(10, 0, 0))
        self.assertNotEqual(a.moment_body_nm, b.moment_body_nm)

    def test_zero_flow_and_zero_kinematic_rate_produce_zero_load(self):
        result = self.model.evaluate([wing(pitch_angle=0.0)], body_velocity_body_mps=(0, 0, 0))
        self.assertEqual(result.force_body_n, (0.0, 0.0, 0.0))
        self.assertEqual(result.moment_body_nm, (0.0, 0.0, 0.0))

    def test_wind_changes_aerodynamic_load_for_same_body_state(self):
        calm = self.model.evaluate([wing()], body_velocity_body_mps=(10, 0, 0))
        headwind = self.model.evaluate(
            [wing()], body_velocity_body_mps=(10, 0, 0), wind_body_mps=(2, 0, 0)
        )
        self.assertNotEqual(calm.force_body_n, headwind.force_body_n)

    def test_duplicate_wing_ids_and_invalid_reference_axes_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "unique"):
            self.model.evaluate(
                [wing("same"), wing("same")], body_velocity_body_mps=(10, 0, 0)
            )
        with self.assertRaisesRegex(ValueError, "orthogonal"):
            KinematicWingInput(
                wing_id="bad",
                hinge_position_body_m=(0, 0, 0),
                span_axis_body=(0, 1, 0),
                stroke_axis_body=(1, 0, 0),
                chord_axis_body=(0, 1, 0),
                normal_axis_body=(0, 0, 1),
                stroke_angle_deg=0,
                stroke_rate_deg_s=0,
                pitch_angle_deg=0,
                pitch_rate_deg_s=0,
                sections=(SECTION,),
            )

    def test_published_dragonfly_kinematics_can_feed_explicit_section_load_model(self):
        rig = DragonflyKinematicRig.from_cfd_point(
            REGISTRY, advance_ratio=0.0, hindwing_phase_difference_deg=180.0
        )
        frame = rig.sample()
        state = frame.wings[0]
        adapted = wing_input_from_kinematic_state(
            wing_id=state.channel,
            hinge_position_body_m=(0, 0, 0),
            span_axis_body=(0, 1, 0),
            stroke_axis_body=(1, 0, 0),
            chord_axis_body=(1, 0, 0),
            normal_axis_body=(0, 0, 1),
            translation_pose=state.translation,
            pitch_state=state.pitch,
            sections=(SECTION,),
        )
        result = self.model.evaluate(
            [adapted], body_velocity_body_mps=(2.5, 0.0, 0.0)
        )
        self.assertEqual(result.wings[0].wing_id, state.channel)
        self.assertTrue(math.isfinite(result.force_body_n[2]))
        self.assertTrue(any("No leading-edge-vortex" in x for x in result.limitations))

    def test_kinematic_state_adapter_uses_translation_and_pitch_rates(self):
        class Translation:
            stroke_angle_deg = 12.0
            stroke_rate_deg_s = 720.0

        class Pitch:
            physical_pitch_deg = 35.0
            pitch_rate_deg_s = -900.0

        adapted = wing_input_from_kinematic_state(
            wing_id="fore-left",
            hinge_position_body_m=(0, 0, 0),
            span_axis_body=(0, 1, 0),
            stroke_axis_body=(1, 0, 0),
            chord_axis_body=(1, 0, 0),
            normal_axis_body=(0, 0, 1),
            translation_pose=Translation(),
            pitch_state=Pitch(),
            sections=(SECTION,),
        )
        self.assertEqual(adapted.stroke_angle_deg, 12.0)
        self.assertEqual(adapted.stroke_rate_deg_s, 720.0)
        self.assertEqual(adapted.pitch_angle_deg, 35.0)
        self.assertEqual(adapted.pitch_rate_deg_s, -900.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
