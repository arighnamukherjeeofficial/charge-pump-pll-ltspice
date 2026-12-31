"""Noise tests of the VCO and the PLL, run in ngspice. Every run repeats exactly.

python noise_tests.py check             independence of the random numbers (no ngspice needed)
python noise_tests.py ring              test 1: known white noise current into one ring node, 8 runs
python noise_tests.py control           test 2: VCO noise as a voltage on the control line of the PLL, 4 runs
python noise_tests.py vco 10 1          test 3, VCO alone: noise across every device; scale 10, run 1
python noise_tests.py pll 10 1          test 3, complete PLL: scale 10, run 1 (about 10 minutes)
python noise_tests.py pll 3 1           the same random numbers with a scale of 3, to test linearity
python noise_tests.py pll 0 1           no noise: the numerical noise of the simulator

The noise is multiplied by the scale and the jitter is divided by it. TRNOISE of ngspice 42
cannot be given a fixed seed, so each noise source is a formula: the fractional part of two
large sine waves, held for one step. The constants depend only on the run and source numbers.
All results are stored in results/ngspice/noise_jitter.csv.
"""
import sys
from concurrent.futures import ThreadPoolExecutor
from threading import Lock

from common import *

KT4 = 4 * KB * TEMP
SETTLE = 6e-6
LOCK = Lock()


def constants(k):
    """Constants of random source k."""
    r = np.random.default_rng(1000 + k)
    a, c = np.round(r.uniform(1.1, 2.9, 2) + r.integers(1, 5, 2) * np.pi * 2 / 7, 6)
    b, d = np.round(r.uniform(0, 6.28, 2), 4)
    p, q = np.round(r.uniform(30000, 90000, 2), 3)
    return [float(x) for x in (p, a, b, q, c, d)]


def random_source(name, node, k, step):
    """Voltage source with uniform random values of unit variance, one per step."""
    p, a, b, q, c, d = constants(k)
    m = f"floor(time/{step:g})"
    h = f"({p}*sin({m}*{a}+{b})+{q}*sin({m}*{c}+{d}))"
    return f"B{name} {node} 0 V=({h}-floor{h}-0.5)*3.4641"


def check(run=1, sources=41, steps=2**17):
    """Compare the generator with independent numbers: block variance and largest correlations."""
    n = np.arange(steps, dtype=float)
    x = []
    for k in range(sources):
        p, a, b, q, c, d = constants(100 * run + k + 1)
        h = p * np.sin(n * a + b) + q * np.sin(n * c + d)
        x.append((h - np.floor(h) - 0.5) * 3.4641)
    x = np.array(x)
    out = {}
    for m in (1, 10, 100, 1000):
        y = x[:, :steps // m * m].reshape(sources, -1, m).sum(2)
        out[f"variance_of_{m}_step_sums_over_{m}"] = float((y.var(1) / m).mean())
    f = np.fft.fft(x)
    corr = lambda i, j: abs(np.fft.ifft(f[i] * np.conj(f[j])).real / steps)
    out["largest_autocorrelation"] = float(max(corr(i, i)[1:].max() for i in range(sources)))
    out["largest_cross_correlation"] = float(max(corr(i, j).max() for i in range(sources) for j in range(i)))
    return out


def ring(runs=8):
    vco = json.loads((CALC / "vco_noise.json").read_text())
    rows = [l.split(",") for l in (NGOUT / "impulse_sensitivity.csv").read_text().split()]
    p, q = np.array([(float(x), float(y) * 1e3) for n, x, y in rows[1:] if n == "N006"]).T
    g = np.interp(np.linspace(0, 1, 200, endpoint=False), np.r_[p - 1, p, p + 1], np.r_[q, q, q])
    amp, step, lags = 2e-6, 0.2e-9, (1, 5, 10, 20)
    predicted = float(np.mean(g**2) * amp**2 * step)

    def one(run):
        net = set_tran(vco_bench(), ".tran 20p 8.2u 0 20p") + "\n".join(
            [random_source("RND", "rnd", 100 * run + 91, step), f"BINJ 0 x1.N006 I={amp}*v(rnd)", ""])
        d = ngspice(net, "v(out)", f"test_ring_{run}")
        e = rising(d[:, 0], d[:, 1])
        per = np.diff(e[e > 0.15e-6])
        per -= per.mean()
        return [float(np.var(np.add.reduceat(per, np.arange(0, len(per) // m * m, m))) / (m / vco["f0_Hz"])) for m in lags]
    with ThreadPoolExecutor(2) as pool:
        c = np.array(list(pool.map(one, range(1, runs + 1))))
    for run, row in enumerate(c, 1):
        for m, v in zip(lags, row):
            store("known noise in ring node", run, 1, f"c_over_{m}_periods_s", v)
    # an edge error that does not accumulate adds a term proportional to 1/m
    x, w = np.c_[np.ones(len(lags)), 1 / np.array(lags)], 1 / c.std(0, ddof=1)
    fit = np.array([np.linalg.lstsq(x * w[:, None], row * w, rcond=None)[0] for row in c])
    return dict(predicted_c_s=predicted, fitted_c_s=float(fit[:, 0].mean()),
                fitted_c_standard_error_s=float(fit[:, 0].std(ddof=1) / np.sqrt(runs)),
                edge_error_s=float(np.sqrt(fit[:, 1].mean() / vco["f0_Hz"] / 2)), runs=runs, lags=lags, mean_c_s=c.mean(0).tolist(),
                standard_deviation_s=c.std(0, ddof=1).tolist(), mean_of_all_s=float(c.mean()),
                run_means_s=c.mean(1).tolist())


def control(runs=4, scale=10, step=0.9731e-9):
    vco = json.loads((CALC / "vco_noise.json").read_text())
    density = 2 * vco["f0_Hz"]**2 * vco["c_s"] / vco["kvco_Hz_per_V"]**2
    amp = scale * np.sqrt(density / (2 * step))
    base = set_tran(netlist("pll_full.cir"), ".tran 0.1n 30u 0 0.05n")

    def one(run):
        net = base
        if run:
            net = base.replace("X3 vctrl en out pll_vco", random_source("RND", "rnd", 100 * run + 92, step)
                               + f"\nBCTL vctrl vcn V={amp:.6g}*v(rnd)\nX3 vcn en out pll_vco")
        d = ngspice(net, "v(out)", f"test_control_{run}")
        e = rising(d[:, 0], d[:, 1])
        e = e[e > SETTLE]
        x = time_error(e)[:len(e) // N * N].reshape(-1, N)      # remove the pattern that repeats with the reference
        return (x - x.mean(0)).var()
    with ThreadPoolExecutor(2) as pool:
        v = list(pool.map(one, range(runs + 1)))
    j = [float(np.sqrt(x - v[0]) / scale * 1e12) for x in v[1:]]
    for run, x in enumerate(j, 1):
        store("PLL with VCO noise on the control line", run, scale, "edge_jitter_ps_rms", x)
    return dict(equivalent_noise_V_per_rtHz=float(np.sqrt(density)), jitter_ps=j, rms_of_runs_ps=float(np.sqrt(np.mean(np.square(j)))))


def add_noise(net, scale, run, step):
    """Thermal noise current across each MOSFET and resistor of the VCO core and pump, and across R1."""
    out, sub, n = [], None, 0
    a = np.sqrt(KT4 / (2 * step))
    tidy = lambda e: re.sub(r"v\(0,(\w+)\)", r"(-v(\1))", re.sub(r"v\((\w+),0\)", r"v(\1)", e))
    for line in net.split("\n"):
        out.append(line)
        h = re.match(r"(?i)\.subckt (\S+)", line)
        if h:
            sub = h[1]
        if re.match(r"(?i)\.ends", line):
            sub = None
        q = line.split()
        if not (sub in ("pll_vco", "pll_chargepump") or (sub is None and line.startswith("R1 "))) or not q or q[0][0] not in "MR":
            continue
        n += 1
        out.append(random_source(f"RN{n}", f"nz{n}", 100 * run + n, step))
        if q[0][0] == "R":
            r = float(q[3].replace("k", "e3"))
            out.append(f"BNZ{n} {q[1]} {q[2]} I={scale}*{a / np.sqrt(r):.5e}*v(nz{n})")
            continue
        d, g, s, b = q[1:5]
        w, l = [float(x.split("=")[1][:-1]) for x in q[6:8]]
        pmos = q[5] == "PCH"
        beta = (75e-6 if pmos else 300e-6) * w / l
        v = lambda x, y: "0" if x == y else tidy(f"v({y},{x})" if pmos else f"v({x},{y})")
        vth = "0.45" if b == s else f"0.09223+0.4*sqrt(0.8+max({v(s, b)},0))"
        out += [f"BOV{n} ov{n} 0 V=max({v(g, s)}-({vth}),0)",
                f"BUU{n} uu{n} 0 V=max(v(ov{n})-max({v(d, s)},0),0)",
                f"BNZ{n} {d} {s} I={scale}*{a * np.sqrt(beta * 2 / 3):.5e}*sqrt(abs((1+0.08*max({v(d, s)},0))"
                f"*(v(ov{n})*v(ov{n})+v(ov{n})*v(uu{n})+v(uu{n})*v(uu{n}))/(abs(v(ov{n}))+abs(v(uu{n}))+1u)))*v(nz{n})"]
    return "\n".join(out)


def direct(circuit, scale, run):
    """Noise across every device of the VCO core (circuit 'vco'), or of the VCO core, pump and R1 ('pll')."""
    if circuit == "vco":
        net, tran, start, step = vco_bench(), ".tran 20p 10u 0 20p", 0.1e-6, 0.1e-9
    else:
        net, tran, start, step = netlist("pll_full.cir"), ".tran 50p 26u 0 50p", SETTLE, 0.2e-9
    if scale:
        net = add_noise(net, scale, run, step)
    d = ngspice(set_tran(net, tran), "v(out)", f"test_{circuit}_{scale:g}_{run}")
    e = rising(d[:, 0], d[:, 1])
    e = e[e > start]
    np.savetxt(WORK / f"edges_{circuit}_{scale:g}_{run}.csv", e, fmt="%.15e")
    div = scale or 1
    if circuit == "vco":
        out = {f"jitter_over_{m}_periods_ps_rms": float(np.std(e[m:] - e[:-m]) / div * 1e12) for m in (1, 20)}
    else:
        out = {"edge_jitter_ps_rms": float(time_error(e).std() / div * 1e12)}
    name = {"vco": "VCO free-running", "pll": "PLL locked"}[circuit] + ("" if scale else " (no noise added)")
    for k, v in out.items():
        store(name, run, scale, k, v)
    return dict(scale=scale, run=run, periods=len(e) - 1, **out)


def store(test, run, scale, quantity, value):
    """Add a result to noise_jitter.csv, or replace the earlier one."""
    path = NGOUT / "noise_jitter.csv"
    head = "test,run,noise_scale,quantity,value"
    key = f"{test},{run},{scale:g},{quantity},"
    with LOCK:
        rows = [l for l in path.read_text().splitlines()[1:] if not l.startswith(key)] if path.exists() else []
        path.write_text("\n".join([head] + sorted(rows + [f"{key}{value:.4g}"])) + "\n")


if __name__ == "__main__":
    kind = sys.argv[1] if len(sys.argv) > 1 else ""
    if kind in ("check", "ring", "control"):
        print(json.dumps(dict(check=check, ring=ring, control=control)[kind](), indent=2))
    elif kind in ("vco", "pll"):
        print(json.dumps(direct(kind, float(sys.argv[2]), int(sys.argv[3])), indent=2))
    else:
        print(__doc__)
