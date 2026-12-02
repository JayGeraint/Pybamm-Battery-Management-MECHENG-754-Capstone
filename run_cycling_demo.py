"""Run a short coupled-degradation cycling demonstration with carried ageing state.

Adapted from the official PyBaMM coupled-degradation example (OKane2022; DFN
with SEI, SEI on cracks, partially reversible plating and stress-driven loss of
active material). The ageing state is carried from cycle to cycle inside one
PyBaMM experiment; it is never reinitialized. Low-rate reference performance
tests (RPTs) are inserted at fixed intervals.

This is a short cycling demonstration of implementation continuity. It is not a
calibrated life prediction: OKane2022 is not fitted to the cells in this
repository, no measured ageing data are used, and no end-of-life is
extrapolated from a short run.

Usage:
    python run_cycling_demo.py --config configs/cycling_pybamm_example.json --out results/my_cycling_example
    python run_cycling_demo.py --config configs/cycling_demo.json --out results/my_cycling_demo
    python run_cycling_demo.py --config configs/cycling_demo.json --numerical-check --out results/my_cycling_check
"""
import argparse
import copy
import json
from pathlib import Path
import time
import numpy as np
import pandas as pd
import pybamm
from run_study import environment
from study_contract import source_hashes, evidence_json

SCOPE = ("Short cycling demonstration of carried ageing state with the uncalibrated "
         "OKane2022 parameter set. Not a life prediction, not fitted to measured ageing "
         "data and not validated against any cell in this repository.")
PLATING_NOTE = ("The plating capacity variable includes reversibly plated lithium; it is "
                "not measured irreversible capacity loss.")
TERMINATION = {"upper": "event: Voltage > ", "lower": "event: Voltage < ",
               "crate": "event: C-rate cut-off", "time": "final time"}
STATE_VARIABLES = {
    "lli_pct": "Loss of lithium inventory [%]",
    "lam_ne_pct": "Loss of active material in negative electrode [%]",
    "lam_pe_pct": "Loss of active material in positive electrode [%]",
    "sei_ah": "Loss of capacity to negative SEI [A.h]",
    "sei_on_cracks_ah": "Loss of capacity to negative SEI on cracks [A.h]",
    "plating_ah": "Loss of capacity to negative lithium plating [A.h]",
    "negative_capacity_ah": "Negative electrode capacity [A.h]",
    "positive_capacity_ah": "Positive electrode capacity [A.h]",
    "throughput_ah": "Throughput capacity [A.h]",
    "total_lithium_mol": "Total lithium [mol]",
    "total_lithium_lost_mol": "Total lithium lost [mol]",
}
LITHIUM_MECHANISMS = [f"Loss of lithium {m} [mol]" for m in [
    "to negative SEI", "to negative SEI on cracks", "to negative lithium plating",
    "to positive SEI", "to positive SEI on cracks", "to positive lithium plating",
    "due to loss of active material in negative electrode",
    "due to loss of active material in positive electrode"]]
TRACE_VARIABLES = {"voltage_v": "Voltage [V]", "current_a": "Current [A]",
                   "temperature_k": "Volume-averaged cell temperature [K]",
                   "discharge_capacity_ah": "Discharge capacity [A.h]",
                   "lli_pct": "Loss of lithium inventory [%]",
                   "sei_ah": "Loss of capacity to negative SEI [A.h]",
                   "plating_ah": "Loss of capacity to negative lithium plating [A.h]"}


def step(text, expect, role=None):
    return {"text": text, "expect": expect, "role": role}


def ageing_cycle(cfg):
    hi, lo = cfg["upper_voltage_v"], cfg["lower_voltage_v"]
    rest = f"Rest for {cfg['rest_minutes']} minutes (1 minute period)"
    return {"kind": "ageing", "steps": [
        step(f"Charge at {cfg['charge_c_rate']}C until {hi} V (10 second period)", "upper", "cc_charge"),
        step(f"Hold at {hi} V until C/{round(1 / cfg['cv_cutoff_c_rate'])} (30 second period)", "crate", "cv_charge"),
        step(rest, "time"),
        step(f"Discharge at {cfg['discharge_c_rate']}C until {lo} V (30 second period)", "lower", "capacity"),
        step(rest, "time")]}


def rpt_cycle(cfg):
    hi, lo = cfg["upper_voltage_v"], cfg["lower_voltage_v"]
    return {"kind": "rpt", "steps": [
        step(f"Charge at 0.3C until {hi} V (5 minute period)", "upper"),
        step(f"Hold at {hi} V until C/100 (5 minute period)", "crate"),
        step("Rest for 1 hour (5 minute period)", "time", "pulse_rest"),
        step("Discharge at 1C for 10 seconds (1 second period)", "time", "pulse"),
        step("Rest for 10 minutes (1 minute period)", "time"),
        step(f"Discharge at 0.1C until {lo} V (5 minute period)", "lower", "capacity"),
        step("Rest for 1 hour (5 minute period)", "time")]}


def plan(cfg):
    """Return the ordered list of cycles; each cycle is a kind plus expected steps."""
    if cfg["protocol"] == "pybamm_example":
        # Verbatim experiment of the official notebook (v25.4.1).
        hold = step("Hold at 4.2 V until C/100 (5 minute period)", "crate")
        charge = step("Charge at 0.3C until 4.2 V (5 minute period)", "upper", "cc_charge")
        rpt = {"kind": "rpt", "steps": [step("Discharge at 0.1C until 2.5 V (5 minute period)", "lower", "capacity")]}
        age = {"kind": "ageing", "steps": [step("Discharge at 1C until 2.5 V", "lower", "capacity"), charge, hold]}
        return ([{"kind": "prep", "steps": [hold]},
                 {"kind": "prep", "steps": [step("Rest for 4 hours (5 minute period)", "time")]},
                 rpt, {"kind": "prep", "steps": [charge]}, {"kind": "prep", "steps": [hold]}]
                + [age] * cfg["ageing_cycles"] + [rpt])
    if cfg["protocol"] == "fast_charge":
        n, every = cfg["ageing_cycles"], cfg["rpt_every"]
        if n <= 0 or every <= 0 or n % every:
            raise ValueError("ageing_cycles must be a positive multiple of rpt_every")
        return [rpt_cycle(cfg)] + ([ageing_cycle(cfg)] * every + [rpt_cycle(cfg)]) * (n // every)
    raise ValueError(f"Unknown protocol: {cfg['protocol']}")


def build(cfg, cycles, initial_state=None):
    options = {k: tuple(v) if isinstance(v, list) else v for k, v in cfg["options"].items()}
    model = pybamm.lithium_ion.DFN(options)
    if initial_state is not None:
        model.set_initial_conditions_from(initial_state)
    params = pybamm.ParameterValues(cfg["parameter_set"])
    if cfg.get("ambient_temperature_c") is not None:
        kelvin = cfg["ambient_temperature_c"] + 273.15
        params.update({"Ambient temperature [K]": kelvin, "Initial temperature [K]": kelvin,
                       "Total heat transfer coefficient [W.m-2.K-1]": float(cfg["heat_transfer_w_m2_k"])})
    experiment = pybamm.Experiment([tuple(s["text"] for s in c["steps"]) for c in cycles])
    solver = None
    if cfg.get("rtol") is not None:
        solver = pybamm.IDAKLUSolver(rtol=cfg["rtol"], atol=cfg["atol"], options={"num_threads": 1})
    return model, pybamm.Simulation(model, parameter_values=params, experiment=experiment,
                                    var_pts=dict(cfg["mesh"]), solver=solver)


def state_dict(model, solution):
    """Every differential/algebraic state with an initial condition, at the solution's last time."""
    last = solution.last_state
    return {v.name: np.asarray(last[v.name].data, dtype=float) for v in model.initial_conditions}


def end_value(sol, name):
    return float(np.asarray(sol[name].entries)[..., -1].reshape(-1)[0])


def cycle_metrics(index, spec, cyc, ageing_done):
    steps = cyc.steps
    row = {"cycle_index": index, "kind": spec["kind"], "ageing_cycles_completed": ageing_done,
           "start_time_h": float(cyc.t[0]) / 3600, "end_time_h": float(cyc.t[-1]) / 3600,
           "step_terminations": json.dumps([None if s is None else str(s.termination) for s in steps])}
    temp = np.asarray(cyc["Volume-averaged cell temperature [K]"].entries) - 273.15
    row.update(start_temperature_c=float(temp[0]), peak_temperature_c=float(temp.max()),
               minimum_electrolyte_mol_m3=float(np.min(cyc["Electrolyte concentration [mol.m-3]"].entries)))
    roles = {s["role"]: steps[i] for i, s in enumerate(spec["steps"]) if s["role"] and i < len(steps)}
    if "capacity" in roles:
        q = roles["capacity"]["Discharge capacity [A.h]"].entries
        row["discharge_capacity_ah"] = float(q[-1] - q[0])
    if "cc_charge" in roles:
        s = roles["cc_charge"]
        q = s["Discharge capacity [A.h]"].entries
        row.update(cc_charge_time_s=float(s.t[-1] - s.t[0]), cc_charge_ah=float(q[0] - q[-1]))
        if "cv_charge" in roles:
            cv = roles["cv_charge"]
            qcv = cv["Discharge capacity [A.h]"].entries
            row.update(total_charge_time_s=float(cv.t[-1] - s.t[0]), total_charge_ah=float(q[0] - qcv[-1]))
    if "pulse" in roles and "pulse_rest" in roles:
        v0 = float(roles["pulse_rest"]["Voltage [V]"].entries[-1])
        pulse = roles["pulse"]
        current = float(pulse["Current [A]"].entries[-1])
        row["resistance_10s_mohm"] = 1000 * (v0 - float(pulse["Voltage [V]"].entries[-1])) / current
    for key, name in STATE_VARIABLES.items():
        row[f"end_{key}"] = end_value(cyc, name)
    return row


def trace(cyc):
    frames = []
    for j, s in enumerate(cyc.steps):
        f = pd.DataFrame({"time_s": s.t, "step": j,
                          **{k: np.asarray(s[v].entries).reshape(-1) for k, v in TRACE_VARIABLES.items()}})
        frames.append(f)
    f = pd.concat(frames, ignore_index=True)
    # Step boundaries share a timestamp; keep the value after the switch.
    f = f[~f.time_s.duplicated(keep="last")].reset_index(drop=True)
    if not np.isfinite(f.to_numpy()).all() or np.any(np.diff(f.time_s) <= 0):
        raise ValueError("Invalid trace: nonfinite value or non-increasing time")
    return f


def continuity_checks(model, cycles, sol, metrics):
    checks = {}
    issues = [f"cycle {i}: planned {len(c['steps'])} steps, got {len(sol.cycles[i].steps)}"
              for i, c in enumerate(cycles[:len(sol.cycles)]) if len(sol.cycles[i].steps) != len(c["steps"])]
    for i, (c, cyc) in enumerate(zip(cycles, sol.cycles)):
        for j, (spec, s) in enumerate(zip(c["steps"], cyc.steps)):
            if s is None or not str(s.termination).startswith(TERMINATION[spec["expect"]]):
                issues.append(f"cycle {i} step {j} '{spec['text']}': {None if s is None else s.termination}")
    checks["completed_as_planned"] = {"passed": len(sol.cycles) == len(cycles) and not issues,
                                      "planned_cycles": len(cycles), "completed_cycles": len(sol.cycles),
                                      "issues": issues[:20]}
    # Every differential state at the start of cycle k equals its value at the end of
    # cycle k-1. Algebraic states (potentials, interfacial currents) legitimately jump
    # when the applied current changes, so they are excluded.
    names = [v.name for v in model.rhs]
    worst, where = 0.0, None
    for i in range(1, len(sol.cycles)):
        before, after = sol.cycles[i - 1].last_state, sol.cycles[i].first_state
        for n in names:
            a, b = np.asarray(before[n].data, float), np.asarray(after[n].data, float)
            rel = float(np.max(np.abs(a - b)) / max(np.max(np.abs(a)), 1e-30))
            if rel > worst:
                worst, where = rel, f"cycle {i}: {n}"
    checks["state_carried_across_cycles"] = {"passed": worst <= 1e-8, "max_relative_jump": worst,
                                             "location": where, "state_variables": len(names),
                                             "threshold": 1e-8}
    m = pd.DataFrame(metrics)
    irreversible = (m.end_sei_ah + m.end_sei_on_cracks_ah).to_numpy()
    mono = {k: float(np.min(np.diff(v))) for k, v in
            [("sei_total_ah", irreversible), ("lam_ne_pct", m.end_lam_ne_pct.to_numpy()),
             ("lam_pe_pct", m.end_lam_pe_pct.to_numpy())]}
    checks["irreversible_losses_monotone"] = {"passed": all(v >= -1e-12 for v in mono.values()),
                                              "minimum_cycle_to_cycle_change": mono}
    age = m[m.kind == "ageing"]
    checks["degradation_accumulates"] = {
        "passed": bool(len(age) > 1 and np.all(np.diff(age.end_sei_ah) > 0)
                       and m.end_lli_pct.iloc[-1] > m.end_lli_pct.iloc[0]),
        "lli_first_cycle_end_pct": float(m.end_lli_pct.iloc[0]),
        "lli_final_pct": float(m.end_lli_pct.iloc[-1])}
    # Lithium accounting: inventory lost from particles and electrolyte must equal the
    # sum of the separately integrated mechanism losses (SEI, SEI on cracks, plating,
    # lithium trapped in lost active material).
    gap, lost = 0.0, 0.0
    for c in sol.cycles:
        total = np.asarray(c["Total lithium lost [mol]"].entries)
        parts = sum(np.asarray(c[n].entries) for n in LITHIUM_MECHANISMS)
        gap, lost = max(gap, float(np.max(np.abs(total - parts)))), max(lost, float(np.max(np.abs(total))))
    initial = float(sol.cycles[0]["Total lithium [mol]"].entries[0])
    checks["lithium_accounting_closed"] = {"passed": gap <= 1e-6 * initial, "max_gap_mol": gap,
                                           "max_total_lost_mol": lost, "initial_total_lithium_mol": initial,
                                           "threshold_mol": 1e-6 * initial}
    core = [c for c in m.columns if c.startswith("end_")] + ["start_temperature_c", "peak_temperature_c"]
    checks["finite_and_physical"] = {"passed": bool(np.isfinite(m[core].to_numpy(float)).all()
                                                    and (m.minimum_electrolyte_mol_m3 > 0).all()),
                                     "minimum_electrolyte_mol_m3": float(m.minimum_electrolyte_mol_m3.min())}
    return checks


def restart_check(cfg, cycles, sol, checkpoint_index, checkpoint_file):
    """Restart one ageing cycle from a saved checkpoint and compare with the continuous run."""
    z = np.load(checkpoint_file)
    state = {k: z[k] for k in z.files}
    nxt = checkpoint_index + 1
    _, sim = build(cfg, [cycles[nxt]], initial_state=state)
    restarted = sim.solve(calc_esoh=False).cycles[0]
    continuous = sol.cycles[nxt]
    a, b = cycle_metrics(nxt, cycles[nxt], continuous, 0), cycle_metrics(nxt, cycles[nxt], restarted, 0)
    keys = ["discharge_capacity_ah", "end_lli_pct", "end_sei_ah", "end_plating_ah", "end_lam_ne_pct"]
    diffs = {k: abs(a[k] - b[k]) / max(abs(a[k]), 1e-30) for k in keys if k in a}
    return {"passed": max(diffs.values()) <= 1e-3, "checkpoint": Path(checkpoint_file).name,
            "restarted_cycle_index": nxt, "relative_differences": diffs, "threshold": 1e-3}


def run(cfg, out=None):
    cycles = plan(cfg)
    model, sim = build(cfg, cycles)
    start = time.perf_counter()
    sol = sim.solve(calc_esoh=False)
    wall = time.perf_counter() - start
    metrics, ageing_done = [], 0
    for i, cyc in enumerate(sol.cycles):
        ageing_done += cycles[i]["kind"] == "ageing"
        metrics.append(cycle_metrics(i, cycles[i], cyc, ageing_done))
    m = pd.DataFrame(metrics)
    checks = continuity_checks(model, cycles, sol, metrics)
    rpt = m[m.kind == "rpt"].reset_index(drop=True)
    rpt.insert(0, "rpt_index", range(len(rpt)))
    rpt["capacity_retention"] = rpt.discharge_capacity_ah / rpt.discharge_capacity_ah.iloc[0]
    if out is not None:
        m.to_csv(out / "Cycle_Metrics.csv", index=False)
        rpt.to_csv(out / "RPT_Metrics.csv", index=False)
        (out / "RPT_Traces").mkdir()
        for k, row in rpt.iterrows():
            trace(sol.cycles[row.cycle_index]).to_csv(
                out / "RPT_Traces" / f"rpt_{k:02d}_after_{row.ageing_cycles_completed:03d}_ageing_cycles.csv", index=False)
        ageing_idx = m.index[m.kind == "ageing"]
        (out / "Ageing_Cycle_Traces").mkdir()
        for i in sorted({ageing_idx[0], ageing_idx[-1]}):
            trace(sol.cycles[i]).to_csv(out / "Ageing_Cycle_Traces" / f"cycle_{i:03d}.csv", index=False)
        # Checkpoints: full model state after every non-ageing cycle that precedes ageing, and at the end.
        (out / "Checkpoints").mkdir()
        marks = [i for i in range(len(cycles) - 1) if cycles[i]["kind"] != "ageing" and cycles[i + 1]["kind"] == "ageing"]
        files = {}
        for i in marks + [len(sol.cycles) - 1]:
            files[i] = out / "Checkpoints" / f"state_after_cycle_{i:03d}.npz"
            np.savez_compressed(files[i], **state_dict(model, sol.cycles[i]))
        checks["checkpoint_restart_reproduces_run"] = restart_check(cfg, cycles, sol, marks[-1], files[marks[-1]])
    return {"cycles": cycles, "solution": sol, "metrics": m, "rpt": rpt, "checks": checks,
            "wall_s": wall, "integrator_s": float(sol.solve_time.value)}


def status(cfg, result):
    rpt = result["rpt"]
    retention = float(rpt.capacity_retention.iloc[-1])
    n = int(result["metrics"].ageing_cycles_completed.iloc[-1])
    age = result["metrics"][result["metrics"].kind == "ageing"]
    return {
        "execution_status": "completed" if all(c["passed"] for c in result["checks"].values()) else "checks_failed",
        "label": cfg["label"], "scope": SCOPE, "plating_interpretation": PLATING_NOTE,
        "wall_s": result["wall_s"], "integrator_s": result["integrator_s"],
        "ageing_cycles_completed": n, "rpt_count": len(rpt),
        "rpt0_capacity_ah": float(rpt.discharge_capacity_ah.iloc[0]),
        "final_rpt_capacity_ah": float(rpt.discharge_capacity_ah.iloc[-1]),
        "final_capacity_retention": retention,
        "eol_threshold_retention": cfg["eol_retention"],
        "eol_reached": retention <= cfg["eol_retention"],
        "eol_statement": (f"Capacity retention {retention:.4f} after {n} ageing cycles; "
                          + ("the EOL threshold was crossed in the simulation." if retention <= cfg["eol_retention"]
                             else "EOL was not reached and no lifetime is extrapolated from this short run.")),
        "final_lli_pct": float(result["metrics"].end_lli_pct.iloc[-1]),
        "final_lam_ne_pct": float(result["metrics"].end_lam_ne_pct.iloc[-1]),
        "final_lam_pe_pct": float(result["metrics"].end_lam_pe_pct.iloc[-1]),
        "peak_temperature_c": float(result["metrics"].peak_temperature_c.max()),
        "peak_temperature_note": "Reported model output under the configured cooling; not a passed operating constraint.",
        "first_ageing_cycle_discharge_ah": float(age.discharge_capacity_ah.iloc[0]),
        "last_ageing_cycle_discharge_ah": float(age.discharge_capacity_ah.iloc[-1]),
        "checks": result["checks"]}


def numerical_check(cfg, out):
    """Compare fresh (first RPT) and aged (last RPT) outputs against mesh and tolerance variants."""
    nc = cfg["numerical_check"]
    base_cfg = dict(copy.deepcopy(cfg), ageing_cycles=nc["ageing_cycles"], rpt_every=nc["rpt_every"])
    runs = {"base": base_cfg}
    for name, update in nc["variants"].items():
        runs[name] = dict(copy.deepcopy(base_cfg), **update)
    results = {}
    for name, c in runs.items():
        r = run(c)
        r["metrics"].to_csv(out / f"Cycle_Metrics_{name}.csv", index=False)
        results[name] = {"rpt": r["rpt"], "metrics": r["metrics"], "wall_s": r["wall_s"],
                         "checks_passed": all(v["passed"] for v in r["checks"].values())}
    acc, rows = nc["acceptance"], []

    def quantities(r):
        rpt, age = r["rpt"], r["metrics"][r["metrics"].kind == "ageing"]
        q = {}
        for state, k in [("fresh", 0), ("aged", len(rpt) - 1)]:
            q[(state, "rpt_capacity_ah")] = (rpt.discharge_capacity_ah.iloc[k], acc["rpt_capacity_rel"])
            if "resistance_10s_mohm" in rpt:
                q[(state, "rpt_resistance_10s_mohm")] = (rpt.resistance_10s_mohm.iloc[k], acc["rpt_resistance_rel"])
        q[("aged", "lli_increment_pct")] = (rpt.end_lli_pct.iloc[-1] - rpt.end_lli_pct.iloc[0], acc["lli_increment_rel"])
        q[("fresh", "ageing_discharge_capacity_ah")] = (age.discharge_capacity_ah.iloc[0], acc["ageing_discharge_capacity_rel"])
        q[("aged", "ageing_discharge_capacity_ah")] = (age.discharge_capacity_ah.iloc[-1], acc["ageing_discharge_capacity_rel"])
        return q

    base_q = quantities(results["base"])
    for name in nc["variants"]:
        for (state, quantity), (value, tol) in quantities(results[name]).items():
            ref = base_q[(state, quantity)][0]
            rel = abs(value - ref) / abs(value)
            rows.append({"variant": name, "state": state, "quantity": quantity, "base": ref,
                         "variant_value": value, "relative_difference": rel, "threshold": tol,
                         "passed": bool(rel <= tol)})
    table = pd.DataFrame(rows)
    table.to_csv(out / "Numerical_Check.csv", index=False)
    report = {"execution_status": "completed", "scope": SCOPE,
              "reference": "relative difference taken against the variant (finer mesh or tighter tolerance)",
              "ageing_cycles": nc["ageing_cycles"], "rpt_every": nc["rpt_every"],
              "wall_s": {k: v["wall_s"] for k, v in results.items()},
              "continuity_checks_passed": {k: v["checks_passed"] for k, v in results.items()},
              "all_passed": bool(table.passed.all()) and all(v["checks_passed"] for v in results.values())}
    evidence_json(out / "Numerical_Check.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", type=Path, default=Path("configs/cycling_demo.json"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--numerical-check", action="store_true",
                        help="Run the mesh/tolerance comparison at fresh and aged states instead of the demo")
    args = parser.parse_args()
    cfg = json.loads(args.config.read_text())
    args.out.mkdir(parents=True, exist_ok=False)
    evidence_json(args.out / "config.json", dict(cfg, config_file=args.config.as_posix(),
                                                 mode="numerical_check" if args.numerical_check else "demo"))
    evidence_json(args.out / "environment.json", dict(environment(), source_sha256=source_hashes()))
    try:
        if args.numerical_check:
            report = numerical_check(cfg, args.out)
            print(json.dumps(report, indent=2))
            if not report["all_passed"]:
                raise ValueError("Numerical check did not pass; see Numerical_Check.csv")
        else:
            result = run(cfg, args.out)
            report = status(cfg, result)
            evidence_json(args.out / "Cycle_Run_Status.json", report)
            failed = [k for k, v in report["checks"].items() if not v["passed"]]
            if failed:
                raise ValueError(f"Continuity checks failed: {failed}")
            print(f"Short cycling demonstration completed: {args.out}")
            print(report["eol_statement"])
    except Exception as exc:
        evidence_json(args.out / "failure.json", {"execution_status": "failed", "error": repr(exc)})
        raise


if __name__ == "__main__":
    main()
