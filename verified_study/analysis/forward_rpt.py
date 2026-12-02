"""Solve case 8's full initial RPT in the author's GEM-2_NC PyBaMM fork."""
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
experiment=pb.Experiment(schedule[4]+schedule[6]*24+schedule[7]+schedule[8])
_,sol,_=li.Run_Breakin(pack[8],experiment,para,pack[6],pack[7],pack[9])
assert len(sol.cycles)==len(experiment.cycles) and all(c is not None for c in sol.cycles)
step=sol.cycles[0].steps[schedule[9]]
q=step["Discharge capacity [A.h]"].entries
cap=float(q[-1]-q[0])
assert 4 < cap < 6
res=li.Get_0p1s_R0(sol,np.arange(1,25),5)[0]
assert np.isfinite(res) and res>0
report=dict(fork_revision="dd80d4f792c2ab00b9acf9e4f6ee6d8f2a0331b8",scope="New beginning-of-life RPT solve; no long-ageing rerun",case=8,experiment=3,temperature_C=25,completed_protocol_blocks=len(sol.cycles),capacity_Ah=cap,resistance_mOhm=float(res),step_count=sum(len(c.steps) for c in sol.cycles),end_time_h=float(sol.t[-1]/3600))
Path(sys.argv[2]).write_text(json.dumps(report,indent=2),encoding="utf8")
print(report)
