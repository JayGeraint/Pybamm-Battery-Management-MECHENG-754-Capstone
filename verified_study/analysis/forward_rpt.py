"""Solve case 8 through the first C/10 capacity measurement in the author's fork.

Add --full-rpt to continue through the pulse train and protocol adjustment.
"""
import json, sys
from pathlib import Path
import numpy as np
import pybamm as pb
src=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(src/"scripts/Reproduce_Li2024"))
import Fun_NC as li
row=li.load_combinations_from_csv(src/"li_bundle/Bundle_8.csv")[0]
assert pb.__version__=="23.4.1" and row["Para_Set"]=="OKane2023" and row["Scan No"]==8
total,between,update=li.Get_tot_cyc("GEM-2",3,25,8)
row.update({"Total ageing cycles":total,"Ageing cycles between RPT":between,"Update cycles for ageing":update})
ratio=row["Initial electrolyte excessive amount ratio"]
pack,para=li.Para_init(row,4.86491)
_,para=li.Initialize_mdic_dry(para,ratio)
schedule=li.Initialize_exp_text(3,4.2,2.5,False)
full="--full-rpt" in sys.argv[3:]
conditions=schedule[4]+schedule[6]*24+schedule[7]+schedule[8] if full else [schedule[4][0][:schedule[9]+1]]
experiment=pb.Experiment(conditions)
_,sol,callback=li.Run_Breakin(pack[8],experiment,para,pack[6],pack[7],pack[9])
assert callback.success and len(sol.cycles)==len(conditions)
assert [len(c.steps) for c in sol.cycles]==experiment.cycle_lengths
step=sol.cycles[0].steps[schedule[9]]
q=step["Discharge capacity [A.h]"].entries
cap=float(q[-1]-q[0])
assert 4 < cap < 6
report=dict(fork_revision="dd80d4f792c2ab00b9acf9e4f6ee6d8f2a0331b8",scope="Full initial RPT" if full else "Beginning-of-life protocol through first C/10 discharge",case=8,experiment=3,temperature_C=25,completed_protocol_blocks=len(sol.cycles),capacity_Ah=cap,step_count=sum(len(c.steps) for c in sol.cycles),end_time_h=float(sol.t[-1]/3600),voltage_at_cutoff_V=float(step["Terminal voltage [V]"].entries[-1]))
if full:
    res=li.Get_0p1s_R0(sol,np.arange(1,25),5)[0]
    assert np.isfinite(res) and res>0
    report["resistance_mOhm"]=float(res)
Path(sys.argv[2]).write_text(json.dumps(report,indent=2),encoding="utf8")
print(report)
