# Short coupled-degradation cycling demonstration

Owner: Joe. Date: 2026-12-02. Status: short cycling demonstration of
implementation continuity. **Not a life prediction.**

This addresses the Joe row of the assignment table in
[IMPLEMENTATION_EVIDENCE_EN.md](IMPLEMENTATION_EVIDENCE_EN.md): reproduce the
official PyBaMM coupled-degradation cycling example in the pinned environment,
adapt the protocol, and export RPT and cycle metrics with continuity checks.

## What was run

| Run | Config | Protocol | Result folder |
|---|---|---|---|
| Reproduction of the official example | `configs/cycling_pybamm_example.json` | Verbatim experiment of the [PyBaMM coupled-degradation notebook](https://docs.pybamm.org/en/v25.4.1/source/examples/notebooks/models/coupled-degradation.html): hold 4.2 V, 4 h rest, C/10 capacity check, 10 x (1C discharge, 0.3C CC-CV to C/100), final C/10 check; isothermal; mesh 5/5/5/30/30; default solver | `results/cycling_demo_20261202/pybamm_example/` |
| Fast-charge cycling demo | `configs/cycling_demo.json` | 50 ageing cycles of 3C CC to 4.2 V + CV to C/20, 20 min rest, 1C discharge to 2.5 V, 20 min rest; RPT before cycle 1 and after every 10 cycles; 25 degrees C ambient, lumped thermal, h = 10 W m-2 K-1; mesh 10/10/10/30/30; IDAKLU rtol 1e-6, atol 1e-8 | `results/cycling_demo_20261202/fast_charge_50/` |
| Mesh and tolerance check | `configs/cycling_demo.json --numerical-check` | Same protocol, 10 ageing cycles (fresh RPT 0 and aged RPT 1), compared with a 2x refined mesh (20/20/20/60/60) and tighter tolerances (rtol 1e-8, atol 1e-10) | `results/cycling_demo_20261202/numerical_check/` |

Model (both runs): full OKane2022 parameter set, DFN with solvent-diffusion
limited SEI, SEI porosity change, partially reversible lithium plating, particle
swelling and cracking (negative) / swelling only (positive), SEI on cracks and
stress-driven loss of active material, exactly as in the official example. The
fast-charge run adds the same lumped thermal model as `run_degradation_demo.py`.

RPT (fast-charge run): 0.3C CC to 4.2 V, CV to C/100, 1 h rest, 10 s 1C pulse
(resistance = voltage drop / current at 10 s), 10 min rest, C/10 discharge to
2.5 V (capacity), 1 h rest.

The ageing state is carried by running every cycle inside one PyBaMM experiment.
No cycle reinitializes the cell.

## Commands

```powershell
.\.venv\Scripts\python.exe run_cycling_demo.py --config configs/cycling_pybamm_example.json --out results/my_cycling_example
.\.venv\Scripts\python.exe run_cycling_demo.py --config configs/cycling_demo.json --out results/my_cycling_demo
.\.venv\Scripts\python.exe run_cycling_demo.py --config configs/cycling_demo.json --numerical-check --out results/my_cycling_check
.\.venv\Scripts\python.exe plot_cycling.py results/my_cycling_demo
```

Like `run_degradation_demo.py`, the script writes `config.json` and
`environment.json` (with source hashes) first, refuses an existing output folder,
and writes `failure.json` before re-raising on any error. A failed continuity
check is an error, not a warning.

Wall time in the cloud container used here (Linux, Python 3.10.20, locked
requirements): example 5 s, 50-cycle demo 260 s, numerical check 62 s + 328 s +
364 s.

## Outputs

| File | Content |
|---|---|
| `Cycle_Metrics.csv` | One row per experiment cycle (`kind` = `rpt`, `ageing` or `prep`): step terminations, start/peak temperature, minimum electrolyte concentration, discharge capacity, CC and CC+CV charge time and charge, RPT 10 s resistance, end-of-cycle LLI, LAM (negative/positive), SEI, SEI-on-cracks and plating capacity variables, electrode capacities, throughput and lithium totals |
| `RPT_Metrics.csv` | RPT rows only, with `capacity_retention` relative to RPT 0 |
| `RPT_Traces/` | Full time series of every RPT (voltage, current, temperature, discharge capacity, LLI, SEI, plating) |
| `Ageing_Cycle_Traces/` | Time series of the first and last ageing cycles |
| `Checkpoints/` | Full model state (`.npz`, about 10 kB) after each RPT that precedes an ageing block and at the end of the run |
| `Cycle_Run_Status.json` | Execution status, scope label, headline values, EOL statement and every continuity check with its evidence |
| `figures/cycling_summary.png` | Made by `plot_cycling.py` |
| `Numerical_Check.csv/.json` | Mesh/tolerance comparison table and verdict |

## Continuity checks (all passed in both runs)

| Check | Criterion | Fast-charge run |
|---|---|---|
| Completed as planned | Every planned cycle and step ran and ended at its requested event (voltage, C-rate cut-off or duration); PyBaMM's silent truncation of an experiment is therefore caught | 56 of 56 cycles (1 initial RPT + 5 x (10 ageing + RPT)) |
| State carried across cycles | Every differential state (17 variables: concentrations, SEI, plating, dead lithium, porosity, active-material fraction, crack length, temperature, counters) at the start of cycle k equals the end of cycle k-1 within 1e-8 relative | max jump 1.1e-11 |
| Irreversible losses monotone | SEI + SEI-on-cracks loss and LAM never decrease from cycle to cycle | passed |
| Degradation accumulates | SEI loss strictly increases over ageing cycles and final LLI exceeds the first-cycle value (no reset) | LLI 0.06% -> 0.46% |
| Lithium accounting closed | Total lithium lost from particles and electrolyte equals the sum of the separately integrated mechanism losses within 1e-6 of total lithium | gap 2.8e-13 mol |
| Finite and physical | All state metrics finite; electrolyte concentration stays positive | min 3.4 mol m-3 |
| Checkpoint restart | Reloading the saved `.npz` state before the last ageing block and re-running one cycle reproduces the continuous run within 1e-3 relative | max 3.6e-5 (plating) |

## Results

Reproduction of the official example (10 cycles): completes all 16 experiment
cycles, C/10 capacity 5.0806 -> 5.0728 A.h (99.85%), LLI 0.194%, LAM negative
0.015%, LAM positive 0.003%.

Fast-charge demo (50 cycles):

| RPT | Ageing cycles | C/10 capacity [A.h] | Retention | 10 s resistance [mOhm] | LLI [%] | LAM neg [%] | LAM pos [%] |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0 | 5.0675 | 100.00% | 32.58 | 0.064 | 0.000 | 0.000 |
| 1 | 10 | 5.0592 | 99.84% | 32.47 | 0.192 | 0.007 | 0.003 |
| 2 | 20 | 5.0534 | 99.72% | 32.53 | 0.276 | 0.014 | 0.007 |
| 3 | 30 | 5.0487 | 99.63% | 32.59 | 0.344 | 0.021 | 0.010 |
| 4 | 40 | 5.0446 | 99.55% | 32.65 | 0.403 | 0.028 | 0.013 |
| 5 | 50 | 5.0408 | 99.47% | 32.72 | 0.457 | 0.035 | 0.017 |

Each 3C CC phase lasts about 15 min and CC+CV about 36 min. The modelled cell
reaches 71 degrees C every cycle and the electrolyte concentration falls to
3.4-21 mol m-3 during the 3C charge (near depletion). These are reported model outputs, not passed
operating limits. Small steps in LLI/SEI after each RPT come from the long
low-rate RPT and its rests, which add calendar-type SEI growth.

**EOL:** capacity retention after 50 cycles is 99.47%. The 80% EOL threshold was
not reached and no lifetime is extrapolated from this run.

## Mesh and tolerance check

All 14 comparisons pass (`Numerical_Check.csv`). Largest relative differences:
refined mesh changes the 10 s resistance by 0.43% (fresh) and 0.47% (aged),
RPT capacity by under 3e-5, and the LLI increment over 10 cycles by 0.13%.
Tighter tolerances change every quantity by under 3e-6. Thresholds were set in
the config before running: capacity 0.5%, resistance 2%, LLI increment 10%.
The check covers fresh and aged (10-cycle) states only; the refined mesh is still
far coarser than the 40/160 mesh used for the fidelity benchmark.

## Limits

- OKane2022 is a published LG M50 parameter set; nothing is fitted to the cells
  or data in this repository, and no measured ageing data are used.
- 50 cycles at under 1% capacity loss cannot show a knee or EOL.
- The plating capacity variable includes reversibly plated lithium; it is not
  measured irreversible capacity loss.
- This uses the full OKane2022 set, not the fidelity benchmark's Chen2020 or the
  four-function transport variant.
- Held-out capacity/EOL errors require the ageing-data handoff (third teammate)
  and are not produced here.
