# Changelog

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
