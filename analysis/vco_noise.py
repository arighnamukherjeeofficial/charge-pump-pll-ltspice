"""Impulse sensitivity of the VCO and its thermal phase noise.

A charge of 0.5 fC is injected into each of 19 nodes at 24 instants of the cycle.
The lasting shift of the output edges gives the sensitivity. Together with the
thermal noise of every device it gives the constant c, with variance = c * tau.
Needs ngspice. Takes a few minutes.
"""
import csv
from concurrent.futures import ThreadPoolExecutor

from common import *

POINTS, SPACING, CHARGE = 24, 6, 0.5e-15
NODES = [f"N{i:03d}" for i in range(1, 20)]


def frequency(v):
    d = ngspice(set_tran(vco_bench(v), ".tran 5p 400n 0 10p"), "v(out)", f"freq_{round(v * 1e4)}")
    e = rising(d[:, 0], d[:, 1])
    e = e[e > 150e-9]
    return (len(e) - 1) / (e[-1] - e[0])


def main():
    d = ngspice(set_tran(vco_bench(), ".tran 5p 400n 0 5p"), "v(out)", "isf_reference")
    e = rising(d[:, 0], d[:, 1])
    e = e[e > 150e-9]
    t0 = (e[-1] - e[0]) / (len(e) - 1)
    f0 = 1 / t0
    kvco = (frequency(VLOCK + 0.05) - frequency(VLOCK - 0.05)) / 0.1

    period = (SPACING + 1 / POINTS) * t0
    start = e[0] + 2 * t0

    def sensitivity(node):
        source = (f"IINJ 0 {node} PULSE(0 {CHARGE / 10e-12:.6g} {start:.8g} 1p 1p 9p {period:.10g})")
        net = set_tran(vco_bench(), f".tran 5p {start + POINTS * period + 20e-9:.6g} 0 5p")
        net = net.replace("RS N002 0 13k", source + "\nRS N002 0 13k")
        d = ngspice(net, "v(out)", f"isf_{node}")
        x = rising(d[:, 0], d[:, 1])
        shift = x - np.arange(len(x)) * t0
        g = []
        for j in range(POINTS):
            tj = start + j * period
            before = (x > tj - 2.2 * t0) & (x < tj - 0.02 * t0)
            after = (x > tj + 3.3 * t0) & (x < tj + period - 0.02 * t0)
            g.append((shift[after].mean() - shift[before].mean()) / CHARGE)
        phase = ((start + np.arange(POINTS) * period - e[0]) / t0) % 1
        order = np.argsort(phase)
        return phase[order], np.array(g)[order]

    with ThreadPoolExecutor(2) as pool:
        gamma = dict(zip(NODES, pool.map(sensitivity, NODES)))
    with open(NGOUT / "impulse_sensitivity.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["node", "fraction_of_period", "time_shift_ps_per_fC"])
        for n in NODES:
            for p, q in zip(*gamma[n]):
                w.writerow([n, f"{p:.4f}", f"{q * 1e-3:.3f}"])

    # device conductances over one period
    body = vco_bench().split(".subckt pll_vco")[1].split(".ends")[0]
    mos = [l.split()[:5] for l in body.splitlines() if l.startswith("M")]
    columns = " ".join(f"@m.x1.{m[0].lower()}[{p}]" for m in mos for p in ("gm", "gds"))
    net = set_tran(vco_bench(), f".tran 5p {e[0] + 3 * t0:.6g} 0 5p\n.save v(out) {columns}")
    d = ngspice(net, "v(out) " + columns, "conductances")
    phase = np.linspace(0, 1, 200, endpoint=False)
    t = e[0] + t0 + phase * t0

    def g_at(node):
        if node not in gamma:                      # supply or ground
            return np.zeros(len(phase))
        p, q = gamma[node]
        return np.interp(phase, np.r_[p - 1, p, p + 1], np.r_[q, q, q])

    part = {}
    for j, m in enumerate(mos):
        gm = np.abs(np.interp(t, d[:, 0], d[:, 2 + 2 * j]))
        gds = np.abs(np.interp(t, d[:, 0], d[:, 3 + 2 * j]))
        gd0 = gm + gds + 1e-15
        eta = gds / gd0
        si = 4 * KB * TEMP * gd0 * (2 / 3) * (1 + eta + eta**2) / (1 + eta)
        part[m[0]] = np.mean((g_at(m[1]) - g_at(m[3]))**2 * si / 2)
    for name, node, r in (("RS", "N002", 13e3), ("RF", "N001", 46e3)):
        part[name] = np.mean(g_at(node)**2) * 4 * KB * TEMP / r / 2
    c = sum(part.values())

    result = dict(f0_Hz=f0, kvco_Hz_per_V=kvco, c_s=c,
                  phase_noise_1MHz_dBc_Hz=10 * np.log10(f0**2 * c / 1e12),
                  period_jitter_ps=np.sqrt(c * t0) * 1e12,
                  share_percent={k: round(100 * v / c, 2) for k, v in sorted(part.items(), key=lambda x: -x[1])})
    save_json(CALC / "vco_noise.json", result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
