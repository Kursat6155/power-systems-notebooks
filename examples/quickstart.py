"""Runnable quickstart matching the README code block."""

from psnb import (
    Bus,
    GeneratingUnit,
    Generator,
    GeneratorCost,
    Line,
    Network,
    assess_base_case,
    case14,
    economic_dispatch,
    n_minus_1,
    ratings_pglib_case14,
    reliability_indices,
    resilience_summary,
    run_loadflow,
    symmetrical_fault,
)

# 1. AC load flow on the IEEE 14-bus test system
result = run_loadflow(case14())
print(f"IEEE 14-bus: {result.iterations} iterations, {result.total_loss_mw:.2f} MW losses")
print(f"Bus 1 voltage: {result.vm[0]:.4f} p.u. at {result.va_deg[0]:.2f} deg")

# 2. Lossless economic dispatch for two illustrative units (100 MW demand)
units = [
    GeneratorCost("G1", a=0.01, b=5.0, c=100.0),
    GeneratorCost("G2", a=0.02, b=2.0, c=50.0),
]
dispatch = economic_dispatch(units, 100.0)
print(f"Dispatch lambda = {dispatch.lam:.3f} $/MWh, cost = {dispatch.total_cost_per_h:.2f} $/h")
print({k: round(v, 2) for k, v in dispatch.outputs_mw.items()})

# 3. Three-phase fault on a simple two-bus network
fault_net = Network(
    name="two-bus",
    buses=[Bus("1", bus_type="slack"), Bus("2")],
    lines=[Line("1", "2", r=0.0, x=0.1)],
    generators=[Generator("1", x_subtransient=0.2)],
)
fault = symmetrical_fault(fault_net, "2")
print(f"Fault at bus 2: {fault.fault_current_pu:.3f} p.u., {fault.fault_mva:.1f} MVA")

# 4. Generation reliability: two illustrative 100 MW units, FOR = 0.02
fleet = [
    GeneratingUnit("G1", capacity_mw=100.0, forced_outage_rate=0.02),
    GeneratingUnit("G2", capacity_mw=100.0, forced_outage_rate=0.02),
]
rel = reliability_indices(fleet, [150.0] * 8760)
print(f"LOLP = {rel.lolp:.5f}, LOLE = {rel.lole_hours:.3f} h/year")

# 5. N-1 branch contingency screening on IEEE 14-bus (PGLib-OPF thermal ratings)
net14 = case14()
ratings = ratings_pglib_case14()
base14 = assess_base_case(net14, ratings_mva=ratings)
print(
    f"N-1 IEEE 14-bus base-case conditions: "
    f"{len(base14.voltage_violations)} voltage, {len(base14.overloads)} overload"
)
n1 = n_minus_1(net14, ratings_mva=ratings, base_case=base14)
n1_summary = resilience_summary(n1)
new_total = sum(len(result.new_violations) for result in n1)
worsened_total = sum(len(result.worsened_violations) for result in n1)
print(
    f"N-1 IEEE 14-bus: {n1_summary.total} outages, {n1_summary.secure} secure, "
    f"{n1_summary.violations} violations (new={new_total}, worsened={worsened_total}; "
    f"PQ high={n1_summary.pq_voltage_high}, PQ low={n1_summary.pq_voltage_low}, "
    f"overload={n1_summary.overload}), {n1_summary.islanding} islanding"
)
