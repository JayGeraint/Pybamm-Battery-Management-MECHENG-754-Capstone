# Fast-charge and ageing study

This directory integrates the discharge validation and cycling model from Yuhui Wu's `joe/cycling` revision `78b2343a5e58207c42efcacd41e6ce77518ad576` with Jay Huang's charge-model comparison and a reproduction of two public ageing experiments. The baseline study used `main` revision `f965a0a6965fb11d2ed291cba92caa23b3719e52`. The parent of this integration retains the proposed 99-case sweep. That sweep changes the transport assumptions and acceptance thresholds, so combining its results with the baseline would change the model-selection question.

## Evidence

| Study | Source | Result |
| --- | --- | --- |
| Chen2020 discharge validation | Fresh solves, 3 measured cells × 4 rates × 3 models | 36 completed. All 12 mean voltage RMSEs reproduce the team's Table V1 to 0.1 mV. |
| Coupled DFN, 50 cycles with 3C charging | Fresh solve, OKane2022 | Six reference tests. Final simulated retention was 99.4723%, peak temperature 71.28 °C, and all seven checks passed. |
| Intermediate charge rates | Previously completed project solves | SPMe met all three tolerances at 1.25C at each temperature. Temperature error excluded it at 1.5C. |
| Li et al., calibration experiment | Published analysis code, six primary experimental summaries, nine archived trajectories | All 864 finite Figure 3 workbook values matched. The largest difference across 54 entries of the printed Table 2 was 0.0322 units or less. |
| Li et al., high-SOC validation | Separate nine-cell Kirkaldy experiment, nine archived trajectories, primary experiment throughput | Five-mechanism SOH RMSE was 5.54, 2.73 and 1.02 percentage points at 10, 25 and 40 °C. All nine model curves matched the corresponding Figure 6 source data. |
| Li et al., new case 8 solve | Author's PyBaMM 23.4.1 fork, published five-mechanism inputs, first five steps of the 25 °C break-in protocol | New C/10 capacity 4.86553050 Ah. Absolute difference from saved simulation below 1e-12 Ah. |

The validation cells cycled at 0.3C charge and 1C discharge. Their ageing history measures capacity and degradation modes on a different protocol from the 3C simulation. The latter reached neither a cycle-life endpoint nor an experimentally verified optimum charging profile. Kirkaldy's charge throughput sums charge and discharge during ageing, excluding break-in and reference tests. The derived throughput coordinates distributed with Li's code differ from those in the original six calibration-cell summaries. `results/external/throughput_basis.csv` quantifies the differences. Repeating the nine Experiment 3 comparisons with the Li coordinate changed each RMSE by less than 1e-8 percentage points. The figure and coordinate sensitivity are included in results/external.

## Repeat the team runs

Start in this directory with CPython 3.10 in a fresh virtual environment. The parent repository contains the three processed discharge files under `data/processed`.

```shell
python -m pip install -r model/requirements-lock.txt
python model/validate_data.py --data-dir ../data/processed --config model/configs/baseline.json --steps 7 12 17 22 --out fresh/discharge
python model/run_cycling_demo.py --config model/configs/cycling_demo.json --out fresh/cycling
python analysis/check_team.py fresh/cycling results/cycling_original fresh/discharge fresh/team_check.json
python model/run_study.py --config results/midrate/config.json --out fresh/midrate
```

`results/cycling` and `results/discharge` contain the independent run outputs. `results/cycling_original` contains Joe's original six RPTs. The 10-cycle mesh and tolerance study in `results/numerics_original` is retained from his released run. Machine timings and floating-point outputs can vary.

## Reproduce the external ageing evidence

Use a separate scientific Python environment with NumPy, pandas, Matplotlib, openpyxl, SciPy and a command-line curl supporting HTTP range requests. The scripts retrieve specific archive members, validate ZIP CRCs and record their SHA-256 digests. The six manifests under `sources` identify the exact inputs. The two smaller author archives are verified against Zenodo's published MD5 values before extraction.

```shell
python analysis/get_notebooks.py inputs
python analysis/fetch_cells.py inputs/kirk exp2
python analysis/fetch_cells.py inputs/kirk3 exp3
python analysis/fetch_cells.py inputs/li li
python analysis/fetch_cells.py inputs/li_axis li_axis
python analysis/fetch_cells.py inputs/li_valid li_valid
python analysis/fetch_cells.py inputs/li_bundle li_bundle
python analysis/reproduce_ageing.py inputs fresh/external
python analysis/verify_citations.py fresh/references_verified.json
```

The replay executes the authors' Figure 3 notebook cell and Table 2 error function, rebuilds the measured mean SOH at each temperature and evaluates only throughput values shared by the experiment and the archived model. `results/external` contains the replayed workbook, error comparisons and the validation sample counts. Reference metadata appear in `references_verified.json`.

For a new forward solve, use the authors' [GEM-2_NC PyBaMM source](https://github.com/RuiheLi/PyBaMM/tree/dd80d4f792c2ab00b9acf9e4f6ee6d8f2a0331b8). Its registered `OKane2023` parameter set and solver APIs are required. Use CPython 3.10 in another virtual environment. Install the dependencies in `analysis/author-requirements.txt`, then install this exact fork revision with `python -m pip install --no-build-isolation --no-deps -e PATH_TO_FORK`. Run `python analysis/forward_rpt.py inputs fresh/external/forward_rpt.json` and repeat `reproduce_ageing.py` to compare case 8's new C/10 capacity with the archive. The default run covers the opening five steps through the first C/10 discharge. The optional --full-rpt argument adds the rest of the reference protocol, including the pulse train. The long ageing curves are the authors' published solves.

## Sources and attribution

- C.-H. Chen et al., LG M50 measured discharge data. [Zenodo 4032561](https://doi.org/10.5281/zenodo.4032561)
- N. Kirkaldy et al., LG M50T ageing experiments, 2024. [Dataset](https://doi.org/10.5281/zenodo.10637534) and [article](https://doi.org/10.1016/j.jpowsour.2024.234185)
- R. Li et al., degradation-mode analysis, 2025. The reproduced workbook and figure derive from the author files released under CC BY 4.0. [Software, results and figures](https://doi.org/10.5281/zenodo.14995785) and [article](https://doi.org/10.1038/s41467-025-57968-3)
