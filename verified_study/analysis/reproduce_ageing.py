"""Replay Li et al. Figure 3 and Table 2 from Kirkaldy RPTs and archived solves.

Usage: python reproduce_ageing.py SOURCES OUTPUT
See README.md for the versioned Zenodo archives and local subdirectories.
"""
import ast
import hashlib
import json
import os
import re
import sys
import pickle
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

src, out = [Path(arg).resolve() for arg in sys.argv[1:3]]
out.mkdir(parents=True,exist_ok=True)
scripts=src/"scripts/Reproduce_Li2024"
book=src/"source_data/Source_Data"
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def cells(name):
    return ["".join(c["source"]) for c in json.loads((scripts/name).read_text(encoding="utf8"))["cells"]]
def function(source, name, env):
    tree = ast.parse(source)
    chosen=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name)
    exec(compile(ast.Module(body=[chosen],type_ignores=[]),name,"exec"),env)
def measured(folder, author_axis=False):
    data,grp={},{}
    for rec in json.loads((folder/"members.json").read_text()):
        path=folder/rec["filename"]
        assert sha(path)==rec["sha256"]
        cell,t=re.search(r"cell ([A-Z]) \((\d+)degC\)",path.name).groups()
        df=pd.read_csv(path,encoding="latin1")
        df=df.rename(columns={c:tgt for c in df for prefix,tgt in [
            ("Charge Throughput","Charge Throughput (A.h)"),("0.1s Resistance","0.1s Resistance (Ohms)"),("Age set av.","Age set average temperature (degC)")] if c.startswith(prefix)})
        assert np.all(np.diff(df["Charge Throughput (A.h)"])>0)
        extracted=df.copy()
        if author_axis:
            ap=src/"li_axis"/path.name.replace("Processed Data","Extracted Data")
            rec=next(r for r in json.loads((src/"li_axis/members.json").read_text()) if r["filename"]==ap.name)
            assert sha(ap)==rec["sha256"]
            extracted=pd.read_csv(ap,index_col=0)
            np.testing.assert_allclose(df["C/10 Capacity [mA h]"],extracted["C/10 Capacity (mA.h)"],rtol=0,atol=1e-4)
            np.testing.assert_array_equal(df["Ageing Cycles"],extracted["Ageing Cycles"])
        extracted.loc[0,"Age set average temperature (degC)"]=float(t)
        data[cell]={"Extract Data":extracted,"DMA":{"LLI_LAM":df}}
        grp.setdefault(t,[]).append(cell)
    for g in grp.values():g.sort()
    return data,grp
n=cells("Reload_Exp2.ipynb")
env=dict(np=np,pd=pd,os=os,plt=plt,mpl=matplotlib)
function((scripts/"Fun_NC.py").read_text(encoding="utf8"),"Get_Cell_Mean_1T_1Exp",env)
function(next(x for x in n if x.startswith("def mean_percentage_error")),"mean_percentage_error",env)
function(next(x for x in n if "def Calculate_MPE_re" in x),"Calculate_MPE_re",env)
data,groups=measured(src/"kirk",True)
case_names=["SEI only","SEI + Dry out","5 coupled"]
cases=[]
for model, picks in [("SEI",[9,18,27]),("SEI_Dry",[9,18,27]),("Full",[4,13,22])]:
    case={}
    for t,idx in zip([10,25,40],picks):
        p=src/"li"/f"{model}_Exp23_Paper_11_fine_{idx}-StructData.json"
        record=next(r for r in json.loads((src/"li/members.json").read_text()) if r["filename"]==p.name)
        assert sha(p)==record["sha256"]
        case[str(t)]=json.loads(p.read_text())
    cases.append(case)
env.update(Cases=cases, Str_cases=case_names, Exp_2_AllData=data, Exp_Any_AllData=data,
           Temp_Cell_Exp_All=[None,groups], target_folder=str(out))
exec(n[9],env)
env["dpi"]=220
figcell=next(x for x in n if "Fig.3.xlsx" in x)
exec(compile(figcell,"Reload_Exp2.ipynb/Fig.3","exec"),env)
plt.close("all")
checks=[]
for sh in pd.ExcelFile(book/"Fig.3.xlsx").sheet_names:
    a=pd.read_excel(book/"Fig.3.xlsx",sheet_name=sh)
    b=pd.read_excel(out/"Fig.3.xlsx",sheet_name=sh)
    assert list(a)==list(b) and a.shape==b.shape
    x,y=a.to_numpy(float),b.to_numpy(float)
    assert np.array_equal(np.isnan(x),np.isnan(y))
    np.testing.assert_array_equal(x,y)
    checks.append(dict(sheet=sh,finite_values=int(np.isfinite(x).sum()),max_abs_delta=float(np.nanmax(abs(x-y)))))
pd.DataFrame(checks).to_csv(out/"figure3_verification.csv",index=False)
# Journal Table 2 rows, in model order and ascending temperature.
published=[[.83,4.41,44.45,100,100,31.52],[.15,5.74,41.69,100,100,31.00],[.86,3.77,45.86,100,100,31.63],
           [.87,6.13,36.25,53.57,35.88,16.91],[.32,4.05,33.84,38.17,32.89,13.78],[.86,5.77,37.56,44.36,24.45,14.45],
           [.42,4.49,25.10,37.64,27.02,11.99],[.88,5.50,22.75,20.58,30.94,10.41],[.57,3.68,31.58,34.18,24.64,12.05]]
rows=[]
for model,case in zip(case_names,cases):
    for t in [10,25,40]:
        vals=env["Calculate_MPE_re"](groups,t,case)
        expected=published[len(rows)]
        rows.append(dict(model=model,temperature_C=t,**dict(zip(["SOH_MPE_pct","resistance_MPE_pct","LLI_MPE_pct","LAM_NE_MPE_pct","LAM_PE_MPE_pct","weighted_index"],vals)),max_absolute_difference_from_printed=float(max(abs(np.array(vals)-expected)))))
pd.DataFrame(rows).to_csv(out/"table2_replay.csv",index=False)
raw,_=measured(src/"kirk")
axis=[]
for c in sorted(data):
    a=data[c]["Extract Data"]["Charge Throughput (A.h)"].to_numpy()/1000
    b=raw[c]["Extract Data"]["Charge Throughput (A.h)"].to_numpy()/1000
    axis.append(dict(cell=c,n=len(a),author_start_kAh=a[0],primary_start_kAh=b[0],end_difference_kAh=a[-1]-b[-1]))
pd.DataFrame(axis).to_csv(out/"throughput_basis.csv",index=False)

# Separate validation protocol. Compare archived Fig. 6 model curves against
# averages rebuilt directly from all three Kirkaldy cells per temperature.
class NumericArchive(pickle.Unpickler):
    """Read only arrays, dtypes and scalars used by the authors' numeric archive."""
    def find_class(self,module,name):
        if module=="numpy" and name in ("dtype","ndarray"): return getattr(np,name)
        if module in ("numpy.core.multiarray","numpy._core.multiarray") and name in ("scalar","_reconstruct"):
            from numpy.core import multiarray
            return getattr(multiarray,name)
        raise ValueError(f"Unexpected archive type {module}.{name}")
data3,gr3=measured(src/"kirk3")
author3,_=measured(src/"kirk3",True)
held=[]
sensitivity=[]
chart,ax=plt.subplots(figsize=(3.6,2.35),layout="constrained")
for i,t in enumerate([10,25,40]):
    pack=env["Get_Cell_Mean_1T_1Exp"](data3,gr3[str(t)])
    es=np.asarray(pack[2]); x=np.asarray(pack[0])
    author_pack=env["Get_Cell_Mean_1T_1Exp"](author3,gr3[str(t)])
    ax_t=np.asarray(author_pack[0])
    empirical=np.asarray(author_pack[2])
    if t==10:
        ax.plot(ax_t,empirical,color="black",marker="o",ms=3,lw=1,label="Three-cell mean")
    sh=f"fig({chr(97+i)})"
    tab=pd.read_excel(book/"Fig.6.xlsx",sheet_name=sh)
    for j,name in enumerate(case_names):
        kind=["SEI","SEI_Dry","Full"][j]
        idx=7+i
        model_file=src/"li_valid"/f"{kind}_Exp1235_NC_Case_{idx}_{idx}_{idx}_Re_0-midc_merge.pkl"
        rec=next(r for r in json.loads((src/"li_valid/members.json").read_text()) if r["filename"]==model_file.name)
        assert sha(model_file)==rec["sha256"]
        with model_file.open("rb") as fp: validation=NumericArchive(fp).load()[0]
        if kind=="Full" and t==25:
            archived={k:float(validation[key][0]) for k,key in [
                ("archived_capacity_Ah","Discharge capacity [A.h]"),
                ("archived_resistance_mOhm","Res_midSOC")]}
            if (out/"forward_rpt.json").is_file():
                check=json.loads((out/"forward_rpt.json").read_text())
                check.update(archived)
                check["absolute_capacity_difference_Ah"]=abs(check["capacity_Ah"]-archived["archived_capacity_Ah"])
                if "resistance_mOhm" in check:
                    check["absolute_resistance_difference_mOhm"]=abs(check["resistance_mOhm"]-archived["archived_resistance_mOhm"])
                (out/"forward_comparison.json").write_text(json.dumps(check,indent=2),encoding="utf8")
        pair=np.column_stack((validation["Throughput capacity [kA.h]"],validation["CDend SOH [%]"]))
        archive_fig_pair=tab.iloc[:,6+2*j:8+2*j].dropna().to_numpy(float)
        figure_matches = pair.shape==archive_fig_pair.shape and np.allclose(pair,archive_fig_pair,atol=1e-7,rtol=0)
        assert figure_matches, (name,t)
        valid=(x>=pair[0,0]) & (x<=pair[-1,0])
        pred=np.interp(x[valid],pair[:,0],pair[:,1])
        delta=pred-es[valid]
        same_axis=(ax_t>=pair[0,0]) & (ax_t<=pair[-1,0])
        axis_residual=np.interp(ax_t[same_axis],pair[:,0],pair[:,1])-empirical[same_axis]
        sensitivity.append(dict(model=name,temperature_C=t,shared_RPT_count=int(same_axis.sum()),total_RPT_count=len(ax_t),author_coordinate_RMSE_pp=float(np.sqrt(np.mean(axis_residual**2))),primary_coordinate_RMSE_pp=float(np.sqrt(np.mean(delta**2)))))
        if t==10 and j in (0,2):
            ax.plot(pair[:,0],pair[:,1],color=["#8f4a29","","#176a85"][j],ls=["--","","-"][j],lw=1.4,label=["SEI only","","Five coupled"][j])
        held.append(dict(model=name,temperature_C=t,cell_ids=" ".join(gr3[str(t)]),source_Fig6_matches_saved_model=bool(figure_matches),shared_RPT_points=int(valid.sum()),total_measured_RPT_points=len(x),last_common_kAh=x[valid][-1],measured_SOH_at_last_common_pct=es[valid][-1],SOH_RMSE_percentage_points=float(np.sqrt(np.mean(delta**2))),SOH_bias_percentage_points=float(delta.mean())))
pd.DataFrame(held).to_csv(out/"experiment3_validation.csv",index=False)
pd.DataFrame(sensitivity).to_csv(out/"experiment3_throughput_sensitivity.csv",index=False)
ax.set(xlabel="Throughput on author coordinate (kAh)",ylabel="Capacity retention (%)")
ax.grid(axis="y",lw=.35,color="#bcbcbc")
ax.tick_params(labelsize=8)
ax.xaxis.label.set_fontsize(8)
ax.yaxis.label.set_fontsize(8)
ax.legend(fontsize=7,frameon=False)
chart.savefig(out/"experiment3_cold.png",dpi=340)
chart.savefig(out/"experiment3_cold.pdf")
plt.close(chart)
print(pd.DataFrame(checks).to_string(index=False),pd.DataFrame(rows).round(3).to_string(index=False),pd.DataFrame(held).round(3).to_string(index=False),sep="\n")
