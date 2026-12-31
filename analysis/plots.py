"""Draw the loop-gain and phase-noise figures from the files in results/calculated."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from common import *

plt.rcParams.update({"font.family": "serif", "font.serif": ["Liberation Serif", "Times New Roman", "DejaVu Serif"],
                     "mathtext.fontset": "stix", "pdf.fonttype": 42, "font.size": 8.5, "axes.labelsize": 9,
                     "xtick.labelsize": 8, "ytick.labelsize": 8, "legend.fontsize": 8, "legend.frameon": False,
                     "axes.spines.top": False, "axes.spines.right": False})
BLUE, RED, GREY = "#185FA5", "#993C1D", "#6B6B6B"
load = lambda name: np.genfromtxt(CALC / name, delimiter=",", names=True)


def save(fig, name):
    fig.savefig(ROOT / "docs" / "img" / f"{name}.png", dpi=200, bbox_inches="tight", pad_inches=0.04)
    plt.close(fig)


def loop_gain():
    d, r = load("loop_gain.csv"), json.loads((CALC / "loop_summary.json").read_text())
    f, fu = d["Hz"], r["sampled"]["unity_gain_Hz"]
    fig, (a, b) = plt.subplots(2, 1, figsize=(3.4, 2.5), sharex=True, layout="constrained")
    for ax, q in ((a, "magnitude_dB"), (b, "phase_deg")):
        ax.semilogx(f, d["averaged_" + q], color=BLUE, lw=1.2, label="averaged loop")
        ax.semilogx(f, d["sampled_" + q], color=RED, lw=1.2, ls="--", label="sampled loop")
        ax.axvline(fu, color=GREY, lw=0.7, ls=":")
    a.axhline(0, color=GREY, lw=0.6)
    b.axhline(-180, color=GREY, lw=0.6)
    a.text(fu * 1.15, 45, f"{fu / 1e3:.0f} kHz", fontsize=8)
    a.set(ylabel="Magnitude (dB)", ylim=(-60, 75), xlim=(1e4, 3e7))
    b.set(xlabel="Frequency (Hz)", ylabel="Phase (deg)", ylim=(-250, -100), yticks=[-240, -180, -120])
    b.legend(loc="lower left")
    save(fig, "bode")


def phase_noise():
    d = load("phase_noise.csv")
    fig, a = plt.subplots(figsize=(3.4, 2.35), layout="constrained")
    for q, c, ls, label, lw in (("vco_unlocked", GREY, "--", "VCO unlocked", 1), ("total", BLUE, "-", "PLL total", 1.9),
                                ("vco", RED, "-.", "VCO", 0.9), ("r1", "#0F6E56", ":", "$R_1$", 1.2),
                                ("charge_pump", "#534AB7", (0, (6, 2)), "Charge pump", 0.9)):
        a.semilogx(d["offset_Hz"], d[q + "_dBc_Hz"], color=c, ls=ls, lw=lw, label=label)
    a.set(xlabel="Offset frequency (Hz)", ylabel="Phase noise (dBc/Hz)", xlim=(1e4, 5e7), ylim=(-160, -60))
    a.legend(loc="upper right", labelspacing=0.3)
    save(fig, "phasenoise")


if __name__ == "__main__":
    loop_gain()
    phase_noise()
