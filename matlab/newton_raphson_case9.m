% NEWTON_RAPHSON_CASE9  Optional MATLAB/Octave companion script.
%
% Same polar Newton-Raphson AC load flow as the Python package for the
% MATPOWER/IEEE 9-bus (WSCC) system.  This file is provided for teaching
% comparison only and is NOT tested in CI.
%
clear; clc;

baseMVA = 100;

% bus: [id type Pd(MW) Qd(MVAr) Gs Bs Vm_initial Va_initial]
% type: 1 = PQ, 2 = PV, 3 = slack
bus = [
    1 3   0.0   0.0 0 0 1.0 0;
    2 2   0.0   0.0 0 0 1.0 0;
    3 2   0.0   0.0 0 0 1.0 0;
    4 1   0.0   0.0 0 0 1.0 0;
    5 1  90.0  30.0 0 0 1.0 0;
    6 1   0.0   0.0 0 0 1.0 0;
    7 1 100.0  35.0 0 0 1.0 0;
    8 1   0.0   0.0 0 0 1.0 0;
    9 1 125.0  50.0 0 0 1.0 0;
];

% generator: [bus Pg(MW) Vg(pu)]
gen = [
    1  72.3 1.040;
    2 163.0 1.025;
    3  85.0 1.025;
];

% branch: [from to r x b ratio angle_deg]
branch = [
    1 4 0.0000 0.0576 0.000 0 0;
    4 5 0.0170 0.0920 0.158 0 0;
    5 6 0.0390 0.1700 0.358 0 0;
    3 6 0.0000 0.0586 0.000 0 0;
    6 7 0.0119 0.1008 0.209 0 0;
    7 8 0.0085 0.0720 0.149 0 0;
    8 2 0.0000 0.0625 0.000 0 0;
    8 9 0.0320 0.1610 0.306 0 0;
    9 4 0.0100 0.0850 0.176 0 0;
];

nb = size(bus, 1);

% Build the bus admittance matrix (MATPOWER branch model).
Y = zeros(nb, nb);
for k = 1:size(branch, 1)
    f = branch(k, 1); t = branch(k, 2);
    ys = 1 / (branch(k, 3) + 1i * branch(k, 4));
    b = branch(k, 5);
    ratio = branch(k, 6);
    if ratio == 0
        ratio = 1;
    end
    tap = ratio * exp(1i * branch(k, 7) * pi / 180);
    ytt = ys + 1i * b / 2;
    yff = ytt / (tap * conj(tap));
    yft = -ys / conj(tap);
    ytf = -ys / tap;
    Y(f, f) = Y(f, f) + yff;
    Y(f, t) = Y(f, t) + yft;
    Y(t, f) = Y(t, f) + ytf;
    Y(t, t) = Y(t, t) + ytt;
end
for i = 1:nb
    Y(i, i) = Y(i, i) + bus(i, 5) + 1i * bus(i, 6);
end

% Specified injections and voltage setpoints.
Pg = zeros(nb, 1);
Vset = ones(nb, 1);
for g = 1:size(gen, 1)
    Pg(gen(g, 1)) = gen(g, 2) / baseMVA;
    Vset(gen(g, 1)) = gen(g, 3);
end
Psp = Pg - bus(:, 3) / baseMVA;
Qsp = -bus(:, 4) / baseMVA;

slack = find(bus(:, 2) == 3);
PV = find(bus(:, 2) == 2);
PQ = find(bus(:, 2) == 1);
pvpq = [PV; PQ];

Vm = ones(nb, 1);
Va = zeros(nb, 1);
Vm([PV; slack]) = Vset([PV; slack]);

tol = 1e-8;
max_iter = 30;
G = real(Y);
B = imag(Y);

for iter = 1:max_iter
    V = Vm .* exp(1i * Va);
    S = V .* conj(Y * V);
    P = real(S);
    Q = imag(S);
    mismatch = [Psp(pvpq) - P(pvpq); Qsp(PQ) - Q(PQ)];
    if max(abs(mismatch)) < tol
        break;
    end

    dtheta = Va * ones(1, nb) - ones(nb, 1) * Va';
    cosd = cos(dtheta);
    sind = sin(dtheta);
    VV = Vm * Vm';

    H = VV .* (G .* sind - B .* cosd);
    H(1:nb+1:end) = -Q - diag(B) .* Vm.^2;

    N = Vm * ones(1, nb) .* (G .* cosd + B .* sind);
    N(1:nb+1:end) = P ./ Vm + diag(G) .* Vm;

    M = -VV .* (G .* cosd + B .* sind);
    M(1:nb+1:end) = P - diag(G) .* Vm.^2;

    L = Vm * ones(1, nb) .* (G .* sind - B .* cosd);
    L(1:nb+1:end) = Q ./ Vm - diag(B) .* Vm;

    J = [H(pvpq, pvpq), N(pvpq, PQ);
         M(PQ, pvpq),   L(PQ, PQ)];
    dx = J \ mismatch;

    n_pvpq = length(pvpq);
    Va(pvpq) = Va(pvpq) + dx(1:n_pvpq);
    Vm(PQ) = Vm(PQ) + dx(n_pvpq + 1:end);
end

fprintf('Newton-Raphson converged in %d iterations (max mismatch %.3e)\n', ...
        iter, max(abs(mismatch)));
for i = 1:nb
    fprintf('Bus %d: |V| = %.6f pu, angle = %8.4f deg\n', ...
            bus(i, 1), Vm(i), Va(i) * 180 / pi);
end
