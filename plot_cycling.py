"""Plot a run_cycling_demo.py output folder: RPT capacity, degradation modes and traces."""
import argparse
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    m = pd.read_csv(args.run / "Cycle_Metrics.csv")
    rpt = pd.read_csv(args.run / "RPT_Metrics.csv")
    status = json.loads((args.run / "Cycle_Run_Status.json").read_text())
    age = m[m.kind == "ageing"]
    fig, ax = plt.subplots(2, 3, figsize=(15, 8.5))
    a = ax[0, 0]
    a.plot(rpt.ageing_cycles_completed, 100 * rpt.capacity_retention, "o-")
    a.set(xlabel="Ageing cycles completed", ylabel="C/10 RPT capacity retention [%]",
          title="RPT capacity (relative to RPT 0)")
    a = ax[0, 1]
    for col, label in [("end_lli_pct", "LLI"), ("end_lam_ne_pct", "LAM negative"), ("end_lam_pe_pct", "LAM positive")]:
        a.plot(age.ageing_cycles_completed, age[col], ".-", label=label)
    a.set(xlabel="Ageing cycle", ylabel="Loss [%]", title="Degradation modes, end of each ageing cycle\n(LLI includes reversibly plated lithium)")
    a.legend()
    a = ax[0, 2]
    a.plot(age.ageing_cycles_completed, 1000 * age.end_sei_ah, label="SEI")
    a.plot(age.ageing_cycles_completed, 1000 * age.end_sei_on_cracks_ah, label="SEI on cracks")
    a.plot(age.ageing_cycles_completed, 1000 * age.end_plating_ah, label="Plating (incl. reversible)")
    a.set(xlabel="Ageing cycle", ylabel="Capacity variable [mAh]", title="Side-reaction lithium, end of cycle")
    a.legend()
    a = ax[1, 0]
    a.plot(age.ageing_cycles_completed, age.discharge_capacity_ah, ".-")
    a.set(xlabel="Ageing cycle", ylabel="Discharge capacity [A.h]", title="Ageing-cycle discharge capacity")
    a = ax[1, 1]
    if "total_charge_time_s" in age:
        a.plot(age.ageing_cycles_completed, age.total_charge_time_s / 60, ".-", label="CC + CV")
        a.plot(age.ageing_cycles_completed, age.cc_charge_time_s / 60, ".-", label="CC only")
        a.set(ylabel="Charge time [min]", title="Charge time per ageing cycle")
        a.legend()
        b = a.twinx()
        b.plot(age.ageing_cycles_completed, age.peak_temperature_c, "r:", label="Peak temperature")
        b.set_ylabel("Peak temperature [degC]", color="r")
    else:
        a.plot(age.ageing_cycles_completed, age.cc_charge_time_s / 60, ".-")
        a.set(ylabel="CC charge time [min]", title="Charge time per ageing cycle")
    a.set_xlabel("Ageing cycle")
    a = ax[1, 2]
    for p in sorted((args.run / "RPT_Traces").glob("rpt_*.csv")):
        t = pd.read_csv(p)
        # The low-rate capacity step is the longest step with discharge (positive) current.
        dis = t[t.current_a > 0].groupby("step").time_s.agg(lambda x: x.max() - x.min())
        seg = t[t.step == dis.idxmax()]
        q = seg.discharge_capacity_ah - seg.discharge_capacity_ah.iloc[0]
        a.plot(q, seg.voltage_v, label=p.stem.replace("_", " "))
    a.set(xlabel="Discharged capacity [A.h]", ylabel="Voltage [V]", title="C/10 RPT discharge curves")
    a.legend(fontsize=7)
    fig.suptitle(f"{status['label']}: {status['eol_statement']}\nShort cycling demonstration, uncalibrated "
                 "OKane2022 parameters; not a life prediction", fontsize=10)
    fig.tight_layout()
    (args.run / "figures").mkdir(exist_ok=True)
    fig.savefig(args.run / "figures" / "cycling_summary.png", dpi=150)
    print("Saved", args.run / "figures" / "cycling_summary.png")


if __name__ == "__main__":
    main()
