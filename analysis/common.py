"""Shared parts of the calculation scripts: circuit values, netlists and ngspice runs."""
import json
import os
import re
import subprocess
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
WORK = Path(__file__).resolve().parent / "work"        # netlists and raw data written by the scripts
CALC = ROOT / "results" / "calculated"
NGOUT = ROOT / "results" / "ngspice"

KB = 1.380649e-23
TEMP = 300.15                 # 27 C
VDD = 1.8
VLOCK = 0.8807                # control voltage in lock (V)
N = 8
FREF = 12.5e6
TREF = 1 / FREF
R1, C1, C2 = 15e3, 40e-12, 2.5e-12


def netlist(name):
    """Return a netlist from ../ngspice without its .control block."""
    return (ROOT / "ngspice" / name).read_text().split(".control")[0]


def vco_bench(vtune=VLOCK):
    return re.sub(r"\.param vtune=.*", f".param vtune={vtune:.6g}", netlist("vco.cir"))


def set_tran(net, line):
    return re.sub(r"(?m)^\.tran .*", line, net)


def ngspice(net, columns, tag, analysis="run", select=""):
    """Run ngspice and return the data written for `columns`; column 0 is time (or the sweep)."""
    WORK.mkdir(exist_ok=True)
    out = WORK / f"{tag}.txt"
    out.unlink(missing_ok=True)
    (WORK / f"{tag}.cir").write_text(
        f"{net}\n.control\nset wr_singlescale\nset wr_vecnames\n{analysis}\n{select}\n"
        f"wrdata {out.name} {columns}\nquit\n.endc\n.end\n")
    r = subprocess.run(["ngspice", "-b", f"{tag}.cir"], cwd=WORK, capture_output=True, text=True)
    if not out.exists():
        raise RuntimeError(r.stdout[-800:] + r.stderr[-800:])
    data = np.loadtxt(out, skiprows=1)
    out.unlink()
    return data


def rising(t, v, level=VDD / 2):
    """Interpolated times at which v rises through level."""
    i = np.where((v[:-1] < level) & (v[1:] >= level))[0]
    return t[i] + (level - v[i]) / (v[i + 1] - v[i]) * (t[i + 1] - t[i])


def time_error(edges):
    """Deviation of the edges from the best-fit uniform clock."""
    k = np.arange(len(edges))
    return edges - np.polyval(np.polyfit(k, edges, 1), k)


def save_json(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n")
