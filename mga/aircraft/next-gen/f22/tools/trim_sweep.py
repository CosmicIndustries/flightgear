#!/usr/bin/env python3
"""Diagnostic sweep for the F-22's 3,000 ft / Mach 1.15 high-q trim failure.

This script never changes the aircraft model or acceptance criteria. It
characterizes whether the trim residual is sensitive to initial throttle /
afterburner state, Mach, or altitude. It is diagnostic evidence only.
"""
from __future__ import annotations

import argparse
import math
import jsbsim

ROOT = ""
MODEL = ""


def make_fdm(altitude_ft: float, mach: float, alpha_deg: float | None = None):
    f = jsbsim.FGFDMExec(ROOT, None)
    f.set_debug_level(0)
    model_root = f"aircraft/{MODEL}"
    f.set_engine_path(model_root + "/Engines")
    f.set_systems_path(model_root + "/Systems")
    f.load_model(MODEL)
    f["ic/h-sl-ft"] = altitude_ft
    f["ic/mach"] = mach
    f["ic/gamma-deg"] = 0.0
    f["ic/psi-true-deg"] = 270.0
    if alpha_deg is not None:
        f["ic/alpha-deg"] = alpha_deg
    f["fcs/gear-cmd-norm"] = 0.0
    f["gear/gear-cmd-norm"] = 0.0
    f.run_ic()
    for engine in range(2):
        f[f"propulsion/engine[{engine}]/set-running"] = 1
    return f


def value(f, path: str) -> float:
    try:
        result = float(f[path])
    except Exception:
        return math.nan
    return result if math.isfinite(result) else math.nan


def run_case(altitude_ft: float, mach: float, requested_throttle: float, debug: bool):
    f = make_fdm(altitude_ft, mach)
    # Spool both cores to military-power speed before entering the trim test.
    for engine in range(2):
        f[f"fcs/throttle-cmd-norm[{engine}]"] = 0.97

    start = f.get_sim_time()
    while f.get_sim_time() < start + 15.0:
        f.run()
        if min(value(f, f"propulsion/engine[{i}]/n2") for i in range(2)) >= 97.0:
            break

    n2_before = [value(f, f"propulsion/engine[{i}]/n2") for i in range(2)]
    # Afterburner mode is prepared as an actual running state, not merely a
    # command bit. Its actuator must have time to reach its detent pre-trim.
    for engine in range(2):
        f[f"fcs/throttle-cmd-norm[{engine}]"] = requested_throttle
    t_cmd = f.get_sim_time()
    while f.get_sim_time() < t_cmd + 5.0:
        f.run()
        if requested_throttle < 0.98:
            if max(value(f, f"fcs/burner-pos-{i}") for i in range(2)) <= 0.001:
                break
        elif min(value(f, f"fcs/burner-pos-{i}") for i in range(2)) >= 0.95:
            break

    pre = {
        "n2": n2_before,
        "burner": [value(f, f"fcs/burner-pos-{i}") for i in range(2)],
        "throttle_pos": [
            value(f, "fcs/throttle-pos-norm"),
            value(f, "fcs/throttle-pos-norm[1]"),
        ],
        "thrust": [
            value(f, f"propulsion/engine[{i}]/thrust-lbs") for i in range(2)
        ],
        "alpha": value(f, "aero/alpha-deg"),
        "qbar": value(f, "aero/qbar-psf"),
    }

    if debug:
        f.set_debug_level(2)
    error = ""
    try:
        f["simulation/do_simple_trim"] = 1
    except jsbsim.TrimFailureError as exc:
        error = str(exc)
    except Exception as exc:
        error = f"unexpected {type(exc).__name__}: {exc}"

    post = {
        "trim_completed": value(f, "simulation/trim-completed"),
        "alpha": value(f, "aero/alpha-deg"),
        "qbar": value(f, "aero/qbar-psf"),
        "udot": value(f, "accelerations/udot-ft_sec2"),
        "wdot": value(f, "accelerations/wdot-ft_sec2"),
        "qdot": value(f, "accelerations/qdot-rad_sec2"),
        "pitch_trim": value(f, "fcs/pitch-trim-cmd-norm"),
        "elevator": value(f, "fcs/elevator-pos-norm"),
        "throttle_cmd": [
            value(f, f"fcs/throttle-cmd-norm[{i}]") for i in range(2)
        ],
        "throttle_pos": [
            value(f, "fcs/throttle-pos-norm"),
            value(f, "fcs/throttle-pos-norm[1]"),
        ],
        "burner": [value(f, f"fcs/burner-pos-{i}") for i in range(2)],
        "thrust": [
            value(f, f"propulsion/engine[{i}]/thrust-lbs") for i in range(2)
        ],
    }
    status = "PASS" if not error and post["trim_completed"] == 1.0 else "FAIL"
    print(
        f"TRIM-SWEEP {status} alt={altitude_ft:.0f}ft M={mach:.3f} "
        f"throttle_cmd={requested_throttle:.3f} "
        f"N2={pre['n2'][0]:.1f}/{pre['n2'][1]:.1f} "
        f"burner={pre['burner'][0]:.2f}/{pre['burner'][1]:.2f} "
        f"thrust={pre['thrust'][0]:.0f}/{pre['thrust'][1]:.0f} "
        f"pre_alpha={pre['alpha']:.2f} qbar={pre['qbar']:.0f} "
        f"post_alpha={post['alpha']:.2f} udot={post['udot']:.2f} "
        f"wdot={post['wdot']:.2f} qdot={post['qdot']:.4f} "
        f"pitch_trim={post['pitch_trim']:.5f} elevator={post['elevator']:.4f} "
        f"post_throttle={post['throttle_pos'][0]:.3f}/{post['throttle_pos'][1]:.3f} "
        f"post_burner={post['burner'][0]:.2f}/{post['burner'][1]:.2f} "
        f"post_thrust={post['thrust'][0]:.0f}/{post['thrust'][1]:.0f} "
        f"error={error or 'none'}",
        flush=True,
    )
    return status == "PASS"


def pitch_trim_response(
    altitude_ft: float, mach: float, alpha_deg: float, command: float
):
    """Measure pitch-trim response with JSBSim's actual suspended trim state.

    FGTrim::DoTrim sets trim_status=true and suspends integration. The F-22
    FCS detects simulation/dt == 0 and selects its direct-to-stabilator trim
    path. This fixture reproduces that mode, rather than testing normal flight.
    """
    f = make_fdm(altitude_ft, mach, alpha_deg)
    for engine in range(2):
        f[f"fcs/throttle-cmd-norm[{engine}]"] = 0.97

    # Do not advance the aircraft before sampling. The previous probe spent
    # 15 s spooling engines in normal flight mode, during which the aircraft
    # moved away from the requested initial alpha; all requested alpha values
    # therefore collapsed to roughly -0.39 deg. Keep the initial condition
    # intact and evaluate the actual zero-dt trim path immediately.
    # Mirror FGTrim::DoTrim state entry.
    f.set_trim_status(True)
    f.suspend_integration()
    f.run()

    f["fcs/pitch-trim-cmd-norm"] = command
    f.run()
    paths = (
        "simulation/dt",
        "fcs/trimming",
        "simulation/dt",
        "fcs/trimming",
        "fcs/pitch-trim-cmd-norm",
        "fcs/pitch-trim-ff",
        "fcs/pitch-rate-integrator",
        "fcs/pitch-rate-error",
        "fcs/pitch-cmd-summer",
        "fcs/el-pitch-cmd",
        "fcs/el-total",
        "fcs/el-reg-scale",
        "fcs/elevator-sel",
        "fcs/elevator-pos-norm",
        "fcs/elevator-pos-rad",
        "fcs/left-elevator-pos-rad",
        "fcs/right-elevator-pos-rad",
        "accelerations/wdot-ft_sec2",
        "accelerations/qdot-rad_sec2",
        "aero/qbar-psf",
        "aero/coefficient/CLalpha",
        "forces/fbz-aero-lbs",
        "accelerations/n-pilot-z-norm",
        "position/h-sl-ft",
        "velocities/mach",
        "propulsion/engine[0]/n2",
        "propulsion/engine[1]/n2",
        "propulsion/engine[0]/thrust-lbs",
        "propulsion/engine[1]/thrust-lbs",
    )
    values = " ".join(
        f"{path.rsplit('/', 1)[-1]}={value(f, path):.5f}" for path in paths
    )
    print(
        f"PITCH-TRIM-RESPONSE alt={altitude_ft:.0f}ft M={mach:.3f} "
        f"alpha_target={alpha_deg:+.2f} command={command:+.2f} "
        f"alpha_live={value(f, 'aero/alpha-deg'):+.3f} "
        f"theta={value(f, 'attitude/theta-deg'):+.3f} {values}",
        flush=True,
    )


def pitch_trim_axis_grid(
    altitude_ft: float, mach: float, requested_throttle: float
) -> None:
    """Probe Qdot versus pitch-trim control after a real engine spool/settle.

    This is a non-gating characterization of the same tQdot/tPitchTrim axis
    used by JSBSim full trim. Unlike the fixed-alpha fixture, the aircraft is
    first allowed to spool and settle at the requested throttle, so the probe
    records the actual resulting alpha/qbar operating point. It does not
    substitute for a complete coupled trim or validate a flight envelope.
    """
    f = make_fdm(altitude_ft, mach)
    for engine in range(2):
        f[f"fcs/throttle-cmd-norm[{engine}]"] = 0.97

    start = f.get_sim_time()
    while f.get_sim_time() < start + 15.0:
        f.run()
        if min(value(f, f"propulsion/engine[{i}]/n2") for i in range(2)) >= 97.0:
            break

    for engine in range(2):
        f[f"fcs/throttle-cmd-norm[{engine}]"] = requested_throttle
    settle_start = f.get_sim_time()
    while f.get_sim_time() < settle_start + 5.0:
        f.run()

    pre = {
        "alpha": value(f, "aero/alpha-deg"),
        "qbar": value(f, "aero/qbar-psf"),
        "mach": value(f, "velocities/mach"),
        "udot": value(f, "accelerations/udot-ft_sec2"),
        "wdot": value(f, "accelerations/wdot-ft_sec2"),
        "qdot": value(f, "accelerations/qdot-rad_sec2"),
        "throttle": value(f, "fcs/throttle-pos-norm"),
        "thrust": value(f, "propulsion/engine[0]/thrust-lbs"),
    }

    # Reproduce FGTrim's suspended-integration state before varying the
    # tPitchTrim control. Log both the C++ trim status and FCS property switch.
    f.set_trim_status(True)
    f.suspend_integration()
    f.run()
    print(
        "PITCH-TRIM-AXIS-BASE "
        f"alt={altitude_ft:.0f}ft requested_throttle={requested_throttle:.3f} "
        f"alpha={pre['alpha']:+.3f} qbar={pre['qbar']:.1f} "
        f"mach={pre['mach']:.4f} udot={pre['udot']:+.4f} "
        f"wdot={pre['wdot']:+.4f} qdot={pre['qdot']:+.5f} "
        f"throttle_pos={pre['throttle']:.4f} thrust={pre['thrust']:.1f} "
        f"dt={value(f, 'simulation/dt'):.8f} "
        f"trim_status={int(f.get_trim_status())} "
        f"fcs_trimming={value(f, 'fcs/trimming'):.1f}",
        flush=True,
    )

    for command in (-1.0, -0.5, -0.1, 0.0, 0.0025, 0.005, 0.0075, 0.01, 0.02, 0.1, 0.5, 1.0):
        f["fcs/pitch-trim-cmd-norm"] = command
        f.run()
        print(
            "PITCH-TRIM-AXIS "
            f"alt={altitude_ft:.0f}ft throttle={requested_throttle:.3f} "
            f"command={command:+.4f} "
            f"alpha={value(f, 'aero/alpha-deg'):+.3f} "
            f"qbar={value(f, 'aero/qbar-psf'):.1f} "
            f"qdot={value(f, 'accelerations/qdot-rad_sec2'):+.6f} "
            f"pitch_trim_ff={value(f, 'fcs/pitch-trim-ff'):+.5f} "
            f"el_total={value(f, 'fcs/el-total'):+.5f} "
            f"el_scale={value(f, 'fcs/el-reg-scale'):+.5f} "
            f"elevator_sel={value(f, 'fcs/elevator-sel'):+.5f} "
            f"elevator_pos={value(f, 'fcs/elevator-pos-norm'):+.5f}",
            flush=True,
        )

    f.set_trim_status(False)
    f.resume_integration()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root")
    parser.add_argument("model")
    args = parser.parse_args()
    global ROOT, MODEL
    ROOT, MODEL = args.root, args.model

    cases = [
        (3000, 0.95, 0.97, False),
        (3000, 1.00, 0.97, False),
        (3000, 1.05, 0.97, False),
        (3000, 1.10, 0.97, False),
        (3000, 1.11, 0.97, False),
        (3000, 1.12, 0.97, False),
        (3000, 1.13, 0.97, False),
        (3000, 1.14, 0.97, False),
        (3000, 1.15, 0.75, True),
        (3000, 1.15, 0.97, False),
        (3000, 1.15, 0.98, False),
        (3000, 1.20, 0.97, False),
        # Similar dynamic-pressure conditions at higher altitude help separate
        # a qbar threshold from a Mach-specific aerodynamic/control issue.
        (5000, 1.19, 0.97, False),
        (10000, 1.29, 0.97, False),
        (5000, 1.15, 0.97, False),
        (10000, 1.15, 0.97, False),
        (20000, 1.15, 0.97, False),
    ]
    passed = 0
    for alt, mach, throttle, debug in cases:
        try:
            if run_case(alt, mach, throttle, debug):
                passed += 1
        except Exception as exc:
            print(
                f"TRIM-SWEEP ERROR alt={alt}ft M={mach:.3f} "
                f"throttle={throttle:.3f}: {type(exc).__name__}: {exc}",
                flush=True,
            )
    print(f"TRIM-SWEEP SUMMARY: {passed}/{len(cases)} cases converged", flush=True)
    print("ALPHA / PITCH-TRIM RESPONSE MATRIX (fine trim resolution):", flush=True)
    # The broad ±1.0 commands only demonstrate actuator saturation. Resolve the
    # small trim-command region around the candidate Wdot-zero angle instead.
    for alpha in (-0.60, -0.56, -0.54, -0.52, -0.50):
        for command in (-0.020, -0.010, -0.005, 0.0, 0.005, 0.010, 0.020):
            try:
                pitch_trim_response(3000, 1.15, alpha, command)
            except Exception as exc:
                print(
                    f"ALPHA-PITCH-RESPONSE ERROR alpha={alpha:+.3f} "
                    f"command={command:+.3f}: {type(exc).__name__}: {exc}",
                    flush=True,
                )
    print("COUPLED-STATE PITCH-TRIM AXIS GRID (post-spool operating point):", flush=True)
    for throttle in (0.75, 0.97):
        try:
            pitch_trim_axis_grid(3000, 1.15, throttle)
        except Exception as exc:
            print(
                f"PITCH-TRIM-AXIS ERROR throttle={throttle:.3f}: "
                f"{type(exc).__name__}: {exc}",
                flush=True,
            )
    # Diagnostic characterization is deliberately non-gating; the primary
    # regression test remains the acceptance gate and still fails independently.


if __name__ == "__main__":
    main()
