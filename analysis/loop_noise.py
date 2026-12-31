"""Loop gain, phase noise and jitter of the locked PLL.

The phase detector acts once per reference period, so the pump current is treated as a
train of impulses. T is the loop gain of the sampled loop, G that of the averaged loop.
Reads vco_noise.json and charge_pump.json. Needs only numpy and scipy.
"""
import csv

from scipy.linalg import expm, solve_discrete_lyapunov
from scipy.optimize import brentq

from common import *

F0 = N * FREF
T_ON = 0.5e-9                 # conduction time of the pump per cycle (s)
WREF = 2 * np.pi * FREF
vco = json.loads((CALC / "vco_noise.json").read_text())
pump = json.loads((CALC / "charge_pump.json").read_text())["currents"]
KV, C_VCO, IP, IN_CP = vco["kvco_Hz_per_V"], vco["c_s"], pump["mean_A"], pump["noise_A_per_rtHz"]
WZ, WP = 1 / (R1 * C1), (C1 + C2) / (R1 * C1 * C2)

Z = lambda s: (1 + s / WZ) / (s * (C1 + C2) * (1 + s / WP))
G = lambda w: IP * KV / N * Z(1j * w) / (1j * w)
M = np.arange(-1500, 1501)


def T(w):
    return np.array([G(x + M * WREF).sum() for x in np.atleast_1d(w)])


deg = lambda z: np.degrees(np.angle(z))
db = lambda s: 10 * np.log10(s / 2)

# open-loop phase noise densities, S = 2 L
S_VCO = lambda f: 2 * F0**2 * C_VCO / f**2


def S_R1(f):
    s = 2j * np.pi * f
    divider = (1 / (s * C2)) / (R1 + 1 / (s * C1) + 1 / (s * C2))
    return 4 * KB * TEMP * R1 * abs(divider)**2 * (KV / f)**2


def S_CP(f):
    return T_ON / TREF * IN_CP**2 * abs(Z(2j * np.pi * f))**2 * (KV / f)**2


def folded(density, f, m_max=400):
    m = np.arange(-m_max, m_max + 1)
    m = m[m != 0]
    return np.array([density(abs(x + m * FREF)).sum() for x in f])


def jitter(f, s, start=1e4):
    k = f >= start
    return np.sqrt(np.trapezoid(s[k], f[k])) / (2 * np.pi * F0)


def state_model():
    """Two filter voltages and the output phase in cycles; the pump acts as an impulse of charge."""
    a = np.array([[-1 / (R1 * C1), 1 / (R1 * C1), 0], [1 / (R1 * C2), -1 / (R1 * C2), 0], [0, KV, 0]])
    j = np.eye(3)
    j[1, 2] = -IP * TREF / N / C2
    return a, j


def covariance_jitter(use_vco, use_r1):
    """rms jitter from the exact covariance, averaged over the eight output edges per reference period."""
    a, j = state_model()
    b = np.array([1 / C1, -1 / C2, 0])
    q = use_r1 * np.outer(b, b) * 2 * KB * TEMP / R1
    q[2, 2] += use_vco * F0**2 * C_VCO
    h = TREF / N
    v = expm(np.block([[-a, q], [np.zeros((3, 3)), a.T]]) * h)
    ad = v[3:, 3:].T
    qd = ad @ v[:3, 3:]
    phi, qt = j, np.zeros((3, 3))
    for _ in range(N):
        phi, qt = ad @ phi, ad @ qt @ ad.T + qd
    p = j @ solve_discrete_lyapunov(phi, qt) @ j.T
    var = []
    for _ in range(N):
        p = ad @ p @ ad.T + qd
        var.append(p[2, 2])
    return np.sqrt(np.mean(var)) / F0


def main():
    wc = brentq(lambda w: abs(G(w)) - 1, 1e5, 1e8)
    wu = brentq(lambda w: abs(T(w)[0]) - 1, 1e6, WREF / 2)
    avg_poles = np.roots([(C1 + C2) / WP, C1 + C2, IP * KV / N / WZ, IP * KV / N])
    a, j = state_model()
    z = np.linalg.eigvals(expm(a * TREF) @ j).astype(complex)
    poles = np.log(z) / TREF

    f = np.logspace(3, np.log10(4.999e7), 4000)
    g, t = G(2 * np.pi * f), T(2 * np.pi * f)
    direct, alias = abs(1 - g / (1 + t))**2, abs(g / (1 + t))**2
    s = {k: direct * d(f) + alias * folded(d, f) for k, d in (("vco", S_VCO), ("r1", S_R1))}
    fold = alias * (folded(S_VCO, f) + folded(S_R1, f))
    s["cp"] = S_CP(f) / abs(1 + t)**2
    total = sum(s.values())
    delay = abs(1 / (1 + g * np.exp(-1j * np.pi * f * TREF)))**2 * (S_VCO(f) + S_R1(f) + S_CP(f))
    rise = s["vco"] / S_VCO(f)
    low = f < 5e6
    k = np.argmax(np.where(low, rise, 0))

    r = dict(
        averaged=dict(unity_gain_Hz=wc / 2 / np.pi, phase_margin_deg=180 + deg(G(wc)),
                      poles_Hz=[str(np.round(p / 2 / np.pi)) for p in avg_poles]),
        sampled=dict(unity_gain_Hz=wu / 2 / np.pi, phase_margin_deg=180 + deg(T(wu)[0]),
                     poles_Hz=[str(np.round(p / 2 / np.pi)) for p in poles],
                     dominant_time_constant_s=float(max(-1 / poles.real))),
        jitter_ps={n: jitter(f, v) * 1e12 for n, v in [*s.items(), ("total", total), ("folded_part", fold)]},
        jitter_covariance_ps=dict(vco=covariance_jitter(1, 0) * 1e12, r1=covariance_jitter(0, 1) * 1e12),
        jitter_with_fixed_delay_ps=jitter(f, delay) * 1e12,
        phase_noise_dBc_Hz={x: float(np.interp(float(x), f, db(total))) for x in ("1e5", "1e6", "1e7")},
        peak=dict(dBc_Hz=float(db(total).max()), offset_Hz=float(f[total.argmax()])),
        vco_noise_rise=dict(max_dB=float(10 * np.log10(rise[k])), offset_Hz=float(f[k]),
                            zero_dB_above_Hz=float(f[np.argmax(rise > 1)])))
    r = json.loads(json.dumps(r, default=float))
    save_json(CALC / "loop_summary.json", r)
    print(json.dumps(r, indent=2))

    with open(CALC / "phase_noise.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["offset_Hz", "total_dBc_Hz", "vco_unlocked_dBc_Hz", "vco_dBc_Hz", "r1_dBc_Hz", "charge_pump_dBc_Hz"])
        for row in zip(f, db(total), db(S_VCO(f)), db(s["vco"]), db(s["r1"]), db(s["cp"])):
            w.writerow([f"{row[0]:.6g}"] + [f"{x:.2f}" for x in row[1:]])
    fg = np.logspace(3.2, np.log10(3e7), 4000)
    gg = G(2 * np.pi * fg)
    tt = np.where(fg < FREF / 2, T(2 * np.pi * fg), np.nan)
    wrap = lambda p: np.where(p > 0, p - 360, p)
    with open(CALC / "loop_gain.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["Hz", "averaged_magnitude_dB", "averaged_phase_deg", "sampled_magnitude_dB", "sampled_phase_deg"])
        for x, y, q in zip(fg, gg, tt):
            low_f = x < FREF / 2
            w.writerow([f"{x:.6g}", f"{20 * np.log10(abs(y)):.3f}", f"{wrap(deg(y)):.3f}",
                        f"{20 * np.log10(abs(q)):.3f}" if low_f else "", f"{wrap(deg(q)):.3f}" if low_f else ""])


if __name__ == "__main__":
    main()
