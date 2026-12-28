# Changelog

## 0.3.0 — 2026-12-28

- Added `dcopf.py`: lossless DC optimal power flow (`dc_opf`) solved with
  `scipy.optimize.linprog(method="highs")`, including nodal prices from the
  nodal-balance duals, branch congestion prices, congestion rent, generator and
  branch outage handling, and series (`x/(r^2+x^2)`) or pure-reactance (`1/x`)
  susceptance conventions plus a direct `ptdf` routine.
- Added `market_cases.py` with PGLib-OPF v23.07 market data: `case5_pjm`,
  `case14_market()` and the congested `case14_market(congested=True)` api
  variant; attributed in `data/NOTICE` (CC BY 4.0; 5-bus system from Li and Bo,
  2010).
- Added `tests/test_dcopf.py`: published PGLib baseline DC costs at five
  significant digits, merit-order check with `limits=False`, nodal prices
  against finite differences, congestion-rent identity, generator optimality
  conditions, PTDF flow identity, a hand-solved three-bus case, the documented
  `1/x` line-model finding, the case5 branch-4 outage cost reduction and error
  handling.
- Added executed notebook `06_dc_opf_nodal_prices.ipynb` (beginner two-bus
  hand calculation, intermediate five-bus market and equations, advanced
  congestion prices, line outage and line model, with three exercises and
  answers), example `examples/nodal_prices.py` and figure
  `docs/img/nodal_prices.png`.
- Added README section "Electricity market: nodal prices" with results table,
  figure, validation against the published PGLib-OPF baseline and limits;
  added SciPy as a runtime dependency and bumped version to 0.3.0.

## 0.2.0 — 2026-12-16

- Added `contingency.py`: N-1 branch outage screening (`n_minus_1`) with
  graph-connectivity islanding detection, Newton-Raphson convergence handling,
  voltage-limit checks, branch loading/overload assessment and documented
  severity performance index (`severity_index`, `resilience_summary`).
- Added `ratings_pglib_case14()` with the published IEEE 14-bus branch thermal
  limits (`rate_a`, MVA) from PGLib-OPF case `pglib_opf_case14_ieee` (IEEE PES
  PGLib-OPF, CC BY 4.0); `case14()` branches now carry these ratings by
  default, with attribution in `data/NOTICE` and the README.
- Kept `ratings_from_base_case` as an optional **stress-test heuristic**
  (130 % of base-case apparent flow, 10 MVA floor), documented as synthetic
  rather than the IEEE 14-bus default.
- Broke contingency violation counts down by type (`pq_voltage_high`,
  `pq_voltage_low`, `overload`) in `resilience_summary`, the README top-5
  table, notebook 05 and example/quickstart output; with the published ratings
  the IEEE 14-bus run reports 12 secure, 7 violations (8 new + 2 worsened:
  9 PQ voltage-high, 0 PQ voltage-low, 1 overload) and 1 islanding.
- Added `notebooks/05_n_minus_1_resilience.ipynb`, example script
  `examples/n1_resilience.py` and README N-1 section with severity figure and
  actual top-5 contingency table.
- Fixed N-1 screening to follow standard contingency-screening practice:
  `assess_base_case` runs and reports the intact base case first, with its
  pre-existing violations listed separately as `base-case conditions`;
  contingencies record `new_violations` and `worsened_violations` and are
  flagged only for new violations or worsening beyond tolerance (0.005 p.u.
  voltage at an already-out-of-band PQ bus, or increased loading on an
  already-overloaded branch).
- Excluded PV/slack generator buses from voltage-limit checks (PQ buses only),
  since their voltages are held at setpoints.
- Changed severity handling: `severity_index` is computed from new/worsened
  contingency violations only and returns `None` for islanding/divergence,
  which are separate non-numeric categories excluded from the ranking and bar
  chart (annotated as `islanding — loss of bus 8 (synchronous condenser)`).
- Added regression tests for base-case-only violations not counted as
  contingency violations, PQ-only voltage checks and worsened-violation
  classification; updated notebook 05, README N-1 section, quickstart output
  and example figure.
- Bumped package version to 0.2.0.

## 0.1.0 — 2026-12-15

- Initial release of `psnb` (package and teaching notebooks).
- `ybus.py`: bus admittance matrix from dataclass buses, lines and tap-changing
  transformers.
- `loadflow.py`: polar Newton–Raphson AC load flow for PQ, PV and slack buses
  with branch flows, losses and divergence handling.
- `cases.py`: IEEE 9-bus (WSCC) and IEEE 14-bus test systems from MATPOWER data.
- `fault.py`: symmetrical three-phase fault current and fault MVA via Zbus.
- `dispatch.py`: lossless economic dispatch by lambda iteration with generator
  limits.
- `reliability.py`: recursive COPT, LOLP and LOLE against hourly loads.
- Four executed notebooks covering load flow, short circuit, economic dispatch
  and reliability.
- Pandapower validation tests, example validation script, README figures and
  an optional MATLAB/Octave Newton–Raphson script for case9 (untested in CI).
