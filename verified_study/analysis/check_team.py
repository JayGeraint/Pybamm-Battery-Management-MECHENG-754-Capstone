"""Compare independent reruns to Joe's retained manuscript and released RPT data."""
from pathlib import Path
import json,sys
import numpy as np
import pandas as pd
cycle, release, discharge, out=map(Path,sys.argv[1:])
c=pd.read_csv(cycle/"RPT_Metrics.csv")
r=pd.read_csv(release/"RPT_Metrics.csv")
assert list(c.ageing_cycles_completed)==list(r.ageing_cycles_completed)==[0,10,20,30,40,50]
s=json.loads((cycle/"Cycle_Run_Status.json").read_text())
assert all(v["passed"] for v in s["checks"].values())
d=pd.read_csv(discharge/"validation_metrics.csv")
assert len(d)==36 and d.status.eq("ok").all()
means=d.pivot_table(index="step",columns="model",values="voltage_rmse_mv")[["SPM","SPMe","DFN"]]
reported=np.array([[71.2,66.4,66.3],[95.3,73.2,72.6],[116.6,68.5,65.2],[145.9,70.0,61.9]])
assert np.array_equal(means.round(1),reported)
cols=["discharge_capacity_ah","resistance_10s_mohm","end_lli_pct","capacity_retention"]
diff=(c[cols]-r[cols]).abs().max()
result={"discharge_cases":len(d),"published_voltage_means_reproduced":12,"capacity_retention":c.capacity_retention.iat[-1],"peak_model_temperature_C":s["peak_temperature_c"],"continuity_checks_passed":len(s["checks"]),"max_across_RPTs_absolute_difference_from_Joe":dict(diff),"final_lli_pct":s["final_lli_pct"]}
out.write_text(json.dumps(result,indent=2),encoding="utf8")
print(result)
