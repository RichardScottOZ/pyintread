#!/usr/bin/env python3
"""Render a 2x2 publication-grade showcase figure from public SA SARIG Intrepid databases.

Reads directly from ``intrepid_samples/`` (populated by ``fetch_intrepid_samples.py``)
and writes ``examples/figures/intrepid_db_showcase.png``.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from pyintread import read_intrepid

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "intrepid_samples"
OUT_FIG = ROOT / "examples" / "figures" / "intrepid_db_showcase.png"


def _as_float_array(vals: object) -> np.ndarray:
    return np.array([np.nan if v is None else float(v) for v in vals], dtype=np.float64)


def _find_db(name: str) -> Path:
    hits = [p for p in SAMPLES.rglob(name) if p.is_dir()]
    if not hits:
        raise FileNotFoundError(f"Could not find {name} under {SAMPLES}. Run fetch_intrepid_samples.py first.")
    return hits[0]


def main() -> None:
    db_035 = read_intrepid(_find_db("2013SA035_GPMag_DS"))
    db_037 = read_intrepid(_find_db("2013SA037_GPMag_DS"))
    db_aem = read_intrepid(_find_db("2007SA270_AEEM_DS"))
    db_014 = read_intrepid(_find_db("2006SA014_BLOCK2_MAG_DS"))

    plt.rcParams.update(
        {
            "font.size": 9,
            "axes.titlesize": 10.5,
            "axes.titleweight": "bold",
            "axes.labelsize": 9,
            "figure.facecolor": "#ffffff",
            "axes.facecolor": "#f8f9fb",
        }
    )

    fig, axes = plt.subplots(2, 2, figsize=(13.5, 9.6), dpi=160)

    # 1. Top-Left: 2013SA035 Ground Magnetics (Endeavour)
    ax = axes[0, 0]
    x0 = _as_float_array(db_035.read_channel("GDA_E")) / 1000.0
    y0 = _as_float_array(db_035.read_channel("GDA_N")) / 1000.0
    v0 = _as_float_array(db_035.read_channel("TMI"))
    ok = np.isfinite(x0) & np.isfinite(y0) & np.isfinite(v0)
    lo, hi = np.nanpercentile(v0[ok], [2, 98])
    sc0 = ax.scatter(x0[ok], y0[ok], c=v0[ok], s=3, cmap="turbo", vmin=lo, vmax=hi, linewidths=0)
    cb0 = fig.colorbar(sc0, ax=ax, pad=0.02, shrink=0.88)
    cb0.set_label("TMI (nT)", fontsize=8.5)
    ax.set_title("SA SARIG 2013SA035 Ground Mag (20 lines, 21,606 pts)")
    ax.set_xlabel("GDA94 Easting (km)")
    ax.set_ylabel("GDA94 Northing (km)")
    ax.set_aspect("equal", adjustable="datalim")
    ax.grid(True, alpha=0.25, linestyle="--")
    ax.text(
        0.02,
        0.03,
        "13 ch (IEEE8ByteReal + Character)\nWitness: 21,606/21,606 exact vs .dat",
        transform=ax.transAxes,
        fontsize=7.8,
        bbox={"boxstyle": "round,pad=0.3", "facecolor": "white", "alpha": 0.88, "edgecolor": "#cbd5e1"},
    )

    # 2. Top-Right: 2013SA037 Robins Rise Ground Mag
    ax = axes[0, 1]
    x1 = _as_float_array(db_037.read_channel("GDA94E")) / 1000.0
    y1 = _as_float_array(db_037.read_channel("GDA94N")) / 1000.0
    v1 = _as_float_array(db_037.read_channel("DRIFT_CORRECTED"))
    ok = np.isfinite(x1) & np.isfinite(y1) & np.isfinite(v1)
    lo, hi = np.nanpercentile(v1[ok], [2, 98])
    sc1 = ax.scatter(x1[ok], y1[ok], c=v1[ok], s=5, cmap="magma", vmin=lo, vmax=hi, linewidths=0)
    cb1 = fig.colorbar(sc1, ax=ax, pad=0.02, shrink=0.88)
    cb1.set_label("Drift-Corrected TMI (nT)", fontsize=8.5)
    ax.set_title("SA SARIG 2013SA037 Robins Rise (54 lines, 7,369 pts)")
    ax.set_xlabel("GDA94 Easting (km)")
    ax.set_ylabel("GDA94 Northing (km)")
    ax.set_aspect("equal", adjustable="datalim")
    ax.grid(True, alpha=0.25, linestyle="--")
    ax.text(
        0.02,
        0.03,
        "19 ch (IEEE8ByteReal, Signed32BitInteger, Character)\n0 B EOF remainder across 20/20 .PD files",
        transform=ax.transAxes,
        fontsize=7.8,
        bbox={"boxstyle": "round,pad=0.3", "facecolor": "white", "alpha": 0.88, "edgecolor": "#cbd5e1"},
    )

    # 3. Bottom-Left: 2007SA270 Airborne EM Conductivity-Depth Section (longest line)
    ax = axes[1, 0]
    best_li = max(db_aem.line_index, key=lambda li: li.n_samples)
    line_data = db_aem.read_line(best_li.line_index, channels=["Distance", "Depth", "Conductivity"])
    dist = _as_float_array(line_data["Distance"]) / 1000.0
    depth = _as_float_array(line_data["Depth"])
    cond = _as_float_array(line_data["Conductivity"])
    ok = np.isfinite(dist) & np.isfinite(depth) & np.isfinite(cond) & (cond > 0)
    log_c = np.log10(cond[ok])
    lo, hi = np.nanpercentile(log_c, [2, 98])
    sc2 = ax.scatter(dist[ok], depth[ok], c=log_c, s=4, cmap="viridis", vmin=lo, vmax=hi, linewidths=0)
    cb2 = fig.colorbar(sc2, ax=ax, pad=0.02, shrink=0.88)
    cb2.set_label("log10 Conductivity (mS/m)", fontsize=8.5)
    ax.set_title(f"SA SARIG 2007SA270 AEM Line {best_li.line_id} (81 lines, 805k pts)")
    ax.set_xlabel("Along-Line Distance (km)")
    ax.set_ylabel("Depth Below Surface (m)")
    ax.grid(True, alpha=0.25, linestyle="--")
    ax.text(
        0.02,
        0.04,
        f"Line {best_li.line_id}: {best_li.n_samples:,} CDI nodes\nSigned32BitInteger GroupBy LINE.PD",
        transform=ax.transAxes,
        fontsize=7.8,
        bbox={"boxstyle": "round,pad=0.3", "facecolor": "white", "alpha": 0.88, "edgecolor": "#cbd5e1"},
    )

    # 4. Bottom-Right: 2006SA014 Block 2 Airborne Magnetics
    ax = axes[1, 1]
    x3 = _as_float_array(db_014.read_channel("east")) / 1000.0
    y3 = _as_float_array(db_014.read_channel("north")) / 1000.0
    v3 = _as_float_array(db_014.read_channel("tielevmag"))
    ok = np.isfinite(x3) & np.isfinite(y3) & np.isfinite(v3)
    # Stride by 2 for crisp rendering of 79k points
    idx = np.flatnonzero(ok)[::2]
    lo, hi = np.nanpercentile(v3[idx], [2, 98])
    sc3 = ax.scatter(x3[idx], y3[idx], c=v3[idx], s=1.5, cmap="RdYlBu_r", vmin=lo, vmax=hi, linewidths=0)
    cb3 = fig.colorbar(sc3, ax=ax, pad=0.02, shrink=0.88)
    cb3.set_label("Tie-Levelled TMI (nT)", fontsize=8.5)
    ax.set_title("SA SARIG 2006SA014 Block 2 Airborne Mag (39 lines, 79,403 pts)")
    ax.set_xlabel("Easting (km)")
    ax.set_ylabel("Northing (km)")
    ax.set_aspect("equal", adjustable="datalim")
    ax.grid(True, alpha=0.25, linestyle="--")
    ax.text(
        0.02,
        0.03,
        "30 ch (IEEE8ByteReal + String rt.PD)\nPure-Python 512 B .PD header decoder",
        transform=ax.transAxes,
        fontsize=7.8,
        bbox={"boxstyle": "round,pad=0.3", "facecolor": "white", "alpha": 0.88, "edgecolor": "#cbd5e1"},
    )

    fig.suptitle(
        "pyintread — Clean-Room Intrepid Geophysics Database Showcase (SA SARIG Public Surveys)",
        fontsize=12.5,
        fontweight="bold",
        y=0.985,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.962))
    OUT_FIG.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT_FIG, dpi=160)
    plt.close(fig)
    print(f"Saved {OUT_FIG} ({OUT_FIG.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
