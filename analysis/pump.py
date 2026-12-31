"""Charge pump: currents and noise at the lock point, and the cause of the static offset.

Part 1 gives the up and down currents and the noise current with both switches on.
Part 2 runs the complete PLL, measures the current of each output transistor in lock,
and splits its charge into the part before and after its switch turns off. It also gives
the delay from each input edge to the detector output and to the switch.
Part 3 repeats this without the junction capacitance at the source node of M7, and with
a fast reference edge, to show what each contributes to the offset.
Needs ngspice. Takes a few minutes.
"""
from common import *


def pump_bench(upb, dnb):
    s = netlist("pll_full.cir")
    head = s[:s.index(".subckt")]
    subs = "".join(re.search(rf"\.subckt {n} .*?\.ends\n", s, re.S)[0]
                   for n in ("pll_inv1", "pll_inv4", "pll_tg", "pll_chargepump"))
    return (f"{head}{subs}X1 upb dnb o pll_chargepump\nVDD VDD 0 1.8\nVUP upb 0 {upb}\nVDN dnb 0 {dnb}\n"
            f"VO o 0 DC {VLOCK} AC 1\n.temp 27\n")


def currents():
    def one(upb, dnb):
        d = ngspice(pump_bench(upb, dnb) + ".dc VO 0.05 1.75 0.01\n", "i(VO)", "pump_dc")
        return abs(np.interp(VLOCK, d[:, 0], d[:, 1]))
    up, down = one(0, VDD), one(VDD, 0)
    d = ngspice(pump_bench(0, 0) + "HN nout 0 VO 1\nRNN nout 0 1e12\n", "onoise_spectrum", "pump_noise",
                "noise v(nout) VO dec 5 10k 1g", "setplot noise1")
    return dict(up_A=up, down_A=down, mean_A=(up + down) / 2, noise_A_per_rtHz=float(np.interp(1e6, d[:, 0], d[:, 1])))


def without_junctions(s):
    """Remove the junctions of M7 and M8 at the source node of M7."""
    for old, new in ((" ad=4.8p as=4.8p pd=21u ps=21u", " ad=0 as=4.8p pd=0 ps=21u"), (" as=7.68p pd=33u ps=33u", " as=0 pd=33u ps=0")):
        line = next(l for l in s.split("\n") if l.startswith("M8 N006 N007" if "4.8p" in old else "M7 out N004"))
        assert old in line
        s = s.replace(line, line.replace(old, new))
    return s


def fast_reference(s):
    """Reference edges of 0.05 ns in place of 1 ns, about the speed of the feedback edges."""
    old = "PULSE(1.8 0 100n 1n 1n {0.5/fref-1n} {1/fref})"
    assert old in s
    return s.replace(old, "PULSE(1.8 0 100n 0.05n 0.05n {0.5/fref-0.05n} {1/fref})")


def offset(mean_current, change=lambda s: s, tag="pump_offset"):
    s = change(netlist("pll_full.cir"))
    s = s.replace("M7 out N004", "M7 dp N004").replace("M9 out N001", "VSP dp out 0\nVSN out dn 0\nM9 dn N001")
    stop, first = 9e-6, 8.2e-6
    s = set_tran(s, f".tran 10p {stop} {first} 10p")
    cols = "v(ref) v(fb) v(x2.n007) v(x2.n009) i(v.x2.vsp) i(v.x2.vsn) v(upb) v(dnb)"
    d = ngspice(s + f".save {cols}\n", cols, tag)
    t, ref, fb, gate_p, gate_n, ip, i_n, upb, dnb = d.T
    r, f = rising(t, VDD - ref), rising(t, VDD - fb)
    q = lambda i, a, b: np.trapezoid(np.interp(g := np.arange(a, b, 5e-12), t, i), g)
    rows = []
    for x in r[1:-1]:
        y = f[np.argmin(abs(f - x))]
        a, b = min(x, y) - 2e-9, min(x, y) + TREF - 2e-9
        p_on = rising(t, VDD - gate_p); p_off = rising(t, gate_p)
        n_on = rising(t, gate_n); n_off = rising(t, VDD - gate_n)
        u_on = rising(t, VDD - upb); d_on = rising(t, VDD - dnb)
        pick = lambda e: e[(e > a) & (e < b)][0]
        p1, p2, n1, n2, u1, d1 = map(pick, (p_on, p_off, n_on, n_off, u_on, d_on))
        rows.append([(y - x), p2 - p1, n2 - n1, q(ip, a, p2), q(ip, p2, b), q(i_n, a, n2), q(i_n, n2, b),
                     u1 - x, d1 - y, p1 - x, n1 - y])
    m = np.mean(rows, axis=0)
    names = ["feedback_minus_reference_s", "up_switch_on_s", "down_switch_on_s", "up_charge_switch_on_C",
             "up_charge_after_off_C", "down_charge_switch_on_C", "down_charge_after_off_C",
             "reference_to_up_output_s", "feedback_to_down_output_s", "reference_to_up_switch_s", "feedback_to_down_switch_s"]
    out = {k: float(v) for k, v in zip(names, m)}
    out["tail_difference_C"] = float(m[4] - m[6])
    out["tail_difference_as_time_s"] = float((m[4] - m[6]) / mean_current)
    out["net_charge_per_cycle_C"] = float(m[3] + m[4] - m[5] - m[6])
    out["periods_averaged"] = len(rows)
    return out


if __name__ == "__main__":
    cur = currents()
    result = dict(currents=cur, offset=offset(cur["mean_A"]),
                  offset_without_junctions_at_M7_source=offset(cur["mean_A"], without_junctions, "pump_offset_nj"),
                  offset_with_fast_reference_edge=offset(cur["mean_A"], fast_reference, "pump_offset_fast"))
    save_json(CALC / "charge_pump.json", result)
    print(json.dumps(result, indent=2))
