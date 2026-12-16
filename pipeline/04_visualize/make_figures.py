#!/usr/bin/env python3
"""
make_figures.py — the figures in the README and docs/.

Run after ../03_score/esg_scores.py and ../03_score/spatial_stats.py.
Writes PNGs to docs/figures/.
"""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "outputs"
FIG = ROOT / "docs" / "figures"
FIG.mkdir(parents=True, exist_ok=True)

INK = "#1f2430"
MUTED = "#6b7280"
PAPER = "#fbfaf7"
CHINATOWN = "#c2410c"   # lantern red-orange
PILSEN = "#0f766e"      # mural teal
NB_COLOR = {"chinatown": CHINATOWN, "pilsen": PILSEN}
NB_LABEL = {"chinatown": "Chinatown", "pilsen": "Pilsen"}

# diverging: below average (plum) -> average (paper) -> above average (green)
DIV = LinearSegmentedColormap.from_list("esg", ["#6d2e5b", "#c98bb0", "#f3efe7", "#8fc0a0", "#1f6f4a"])
DIM_TITLE = {"E": "Environmental", "S": "Social", "G": "Governance", "ESG": "Integrated ESG"}
DIM_NOTE = {
    "E": "greenery · shade · blank walls",
    "S": "people · vehicle pressure",
    "G": "sidewalk · lights, poles, signs",
    "ESG": "z((E + S + G) / 3)",
}

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "figure.facecolor": PAPER,
    "axes.facecolor": PAPER,
    "savefig.facecolor": PAPER,
    "axes.edgecolor": MUTED,
    "text.color": INK,
    "axes.labelcolor": INK,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
})


def load():
    bg = gpd.read_file(OUT / "bg_scores.geojson").to_crs(32616)
    pts = pd.read_csv(OUT / "point_scores.csv")
    pts = gpd.GeoDataFrame(pts, geometry=gpd.points_from_xy(pts.lon, pts.lat), crs=4326).to_crs(32616)
    nb = bg.dissolve("neighborhood").reset_index()
    lisa = gpd.read_file(OUT / "lisa_ESG.geojson").to_crs(32616) if (OUT / "lisa_ESG.geojson").exists() else None
    return bg, pts, nb, lisa


def outline(ax, nb, lw=1.6):
    for _, r in nb.iterrows():
        gpd.GeoSeries([r.geometry], crs=nb.crs).boundary.plot(ax=ax, color=NB_COLOR[r.neighborhood], lw=lw, zorder=5)


def label_neighborhoods(ax, nb, dy=0):
    for _, r in nb.iterrows():
        c = r.geometry.centroid
        x = c.x + (650 if r.neighborhood == "chinatown" else -900)
        ax.text(x, r.geometry.bounds[3] + 120 + dy, NB_LABEL[r.neighborhood], ha="center", va="bottom",
                fontsize=10, fontweight="bold", color=NB_COLOR[r.neighborhood])


def fig_hero(pts, nb):
    """2,029 sampling points, each one colored by its own ESG score."""
    bg_dark = "#14161c"
    fig = plt.figure(figsize=(12, 7.2), facecolor=bg_dark)
    ax = fig.add_axes([0.02, 0.02, 0.96, 0.78], facecolor=bg_dark)
    norm = TwoSlopeNorm(vmin=-1.6, vcenter=0, vmax=1.6)
    cmap = LinearSegmentedColormap.from_list(
        "night", ["#ff4fa3", "#a5487f", "#4a4560", "#3f6b5a", "#3fe08f"])
    p = pts.sort_values("ESG", key=np.abs)
    ax.scatter(p.geometry.x, p.geometry.y, c=p.ESG.clip(-1.6, 1.6), cmap=cmap, norm=norm,
               s=11, linewidths=0, alpha=0.95)
    for _, r in nb.iterrows():
        gpd.GeoSeries([r.geometry], crs=nb.crs).boundary.plot(ax=ax, color="#ffffff", lw=0.6, alpha=0.3)
        c = r.geometry.centroid
        x = c.x + (450 if r.neighborhood == "chinatown" else -700)
        ax.text(x, r.geometry.bounds[3] + 140, NB_LABEL[r.neighborhood].upper(), color="#f3efe7",
                fontsize=11, ha="center", va="bottom", alpha=0.85, fontweight="bold")
    ax.set_axis_off()
    ax.set_aspect("equal")
    fig.text(0.03, 0.95, "SEEN FROM THE STREET", color="#f3efe7", fontsize=24, fontweight="bold", va="top")
    fig.text(0.03, 0.885, "7,938 Street View images  ·  2,029 points  ·  32 block groups  ·  Chicago",
             color="#a8adb8", fontsize=11.5, va="top")
    fig.text(0.97, 0.95, "each dot is one street-level ESG reading", color="#a8adb8", fontsize=10,
             ha="right", va="top")
    fig.text(0.97, 0.915, "pink = below average     green = above average", color="#a8adb8",
             fontsize=10, ha="right", va="top")
    fig.savefig(FIG / "hero_points.png", dpi=200, facecolor=bg_dark, pad_inches=0.1)
    plt.close(fig)


def fig_maps(bg, nb):
    fig, axes = plt.subplots(1, 4, figsize=(16, 4.4))
    fig.subplots_adjust(top=0.80, bottom=0.2, wspace=0.05)
    norm = TwoSlopeNorm(vmin=-0.85, vcenter=0, vmax=0.85)
    for ax, dim in zip(axes, ["E", "S", "G", "ESG"]):
        bg.plot(ax=ax, column=dim, cmap=DIV, norm=norm, edgecolor="white", linewidth=0.6)
        outline(ax, nb, 1.4)
        ax.set_axis_off()
        ax.set_title(DIM_TITLE[dim], fontsize=13, fontweight="bold", loc="left", color=INK)
        ax.text(0, 1.0, DIM_NOTE[dim], transform=ax.transAxes, fontsize=9, color=MUTED, va="bottom")
    sm = plt.cm.ScalarMappable(norm=norm, cmap=DIV)
    cax = fig.add_axes([0.3, 0.1, 0.4, 0.03])
    cb = fig.colorbar(sm, cax=cax, orientation="horizontal")
    cb.set_label("block-group score (z, mean of points) — higher is better", color=INK)
    cb.outline.set_visible(False)
    handles = [Line2D([], [], color=CHINATOWN, lw=2, label="Chinatown (Armour Square)"),
               Line2D([], [], color=PILSEN, lw=2, label="Pilsen (Lower West Side)")]
    fig.legend(handles=handles, loc="upper right", bbox_to_anchor=(0.98, 0.99), frameon=False, ncol=2, fontsize=9)
    fig.savefig(FIG / "esg_maps.png", dpi=180, bbox_inches="tight")
    plt.close(fig)


def fig_lisa(lisa, nb):
    if lisa is None:
        return
    colors = {"HH": "#1f6f4a", "LL": "#6d2e5b", "HL": "#8fc0a0", "LH": "#c98bb0", "Not significant": "#e7e2d8"}
    labels = {"HH": "High–High cluster", "LL": "Low–Low cluster", "HL": "High–Low outlier",
              "LH": "Low–High outlier", "Not significant": "Not significant"}
    fig, ax = plt.subplots(figsize=(7.5, 5))
    lisa.plot(ax=ax, color=lisa.cluster.map(colors), edgecolor="white", linewidth=0.7)
    outline(ax, nb, 1.6)
    label_neighborhoods(ax, nb)
    ax.set_axis_off()
    ax.set_title("Where streetscape advantage clusters\nLocal Moran's I on the integrated ESG index",
                 loc="left", fontsize=12, fontweight="bold")
    present = [k for k in colors if k in set(lisa.cluster)]
    ax.legend(handles=[Patch(color=colors[k], label=labels[k]) for k in present],
              loc="lower left", frameon=False, fontsize=9)
    ax.text(1, -0.02, "Global Moran's I = 0.306, z = 2.64, p = 0.008 · inverse distance, 803.6 m band, 499 permutations",
            transform=ax.transAxes, ha="right", va="top", fontsize=8, color=MUTED)
    fig.savefig(FIG / "lisa_clusters.png", dpi=180, bbox_inches="tight")
    plt.close(fig)


def fig_tradeoff(bg):
    """The greenest block group has the lowest Social score."""
    fig, ax = plt.subplots(figsize=(7, 5.6))
    ax.axhline(0, color="#d6d0c4", lw=1)
    ax.axvline(0, color="#d6d0c4", lw=1)
    for nbh, d in bg.groupby("neighborhood"):
        ax.scatter(d.E, d.S, s=40 + d.n_points * 0.6, color=NB_COLOR[nbh], alpha=0.85,
                   edgecolor="white", linewidth=0.8, label=NB_LABEL[nbh], zorder=3)
    top = bg.loc[bg.E.idxmax()]
    ax.annotate("greenest block group in the study area…\n…and the lowest Social score:\n"
                "tree-lined, but parked cars fill the street",
                xy=(top.E, top.S), xytext=(-0.62, -0.62), fontsize=9, color=INK,
                arrowprops=dict(arrowstyle="-", color=MUTED, lw=0.8))
    core = bg.loc[bg.S.idxmax()]
    ax.annotate("Chinatown commercial core", xy=(core.E, core.S), xytext=(core.E - 0.62, core.S + 0.03),
                fontsize=9, color=INK, arrowprops=dict(arrowstyle="-", color=MUTED, lw=0.8))
    rho = bg.E.rank().corr(bg.S.rank())
    ax.set_xlabel("Environmental score (E)")
    ax.set_ylabel("Social score (S)")
    ax.set_title("Dimensions do not move together", loc="left", fontsize=13, fontweight="bold", pad=22)
    ax.text(0, 1.02, f"32 block groups · Spearman ρ(E, S) = {rho:.2f} · dot size = sampling points",
            transform=ax.transAxes, fontsize=9, color=MUTED, va="bottom")
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
    ax.legend(frameon=False, loc="upper left", bbox_to_anchor=(0, -0.1), ncol=2)
    fig.savefig(FIG / "e_vs_s_tradeoff.png", dpi=180, bbox_inches="tight")
    plt.close(fig)


def fig_compare(bg):
    fig, ax = plt.subplots(figsize=(9, 4.4))
    dims = ["E", "S", "G", "ESG"]
    rng = np.random.default_rng(3)
    for i, dim in enumerate(dims):
        for j, nbh in enumerate(["chinatown", "pilsen"]):
            v = bg.loc[bg.neighborhood == nbh, dim]
            x = i + (j - 0.5) * 0.36
            ax.scatter(x + rng.uniform(-0.07, 0.07, len(v)), v, s=26, color=NB_COLOR[nbh], alpha=0.75,
                       edgecolor="white", linewidth=0.5, zorder=3)
            ax.hlines(v.mean(), x - 0.13, x + 0.13, color=NB_COLOR[nbh], lw=3, zorder=4)
        c, p = bg.loc[bg.neighborhood == "chinatown", dim], bg.loc[bg.neighborhood == "pilsen", dim]
        sp = np.sqrt(((len(c) - 1) * c.var() + (len(p) - 1) * p.var()) / (len(c) + len(p) - 2))
        d = (c.mean() - p.mean()) / sp
        ax.text(i, 0.95, f"d = {d:+.2f}", ha="center", fontsize=9.5,
                color=INK if abs(d) > 0.8 else MUTED, fontweight="bold" if abs(d) > 0.8 else "normal")
    ax.axhline(0, color="#d6d0c4", lw=1, zorder=1)
    ax.set_xticks(range(4), [DIM_TITLE[d] for d in dims])
    ax.set_ylim(-1.0, 1.08)
    ax.set_ylabel("block-group score")
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
    ax.set_title("Chinatown leads on Social, Pilsen on Environmental", loc="left", fontsize=13, fontweight="bold")
    ax.legend(handles=[Line2D([], [], marker="o", ls="", color=CHINATOWN, label="Chinatown (8 BGs)"),
                       Line2D([], [], marker="o", ls="", color=PILSEN, label="Pilsen (24 BGs)")],
              frameon=False, loc="lower right", ncol=2)
    ax.text(0, -0.16, "Bar = neighborhood mean. d = Cohen's d, positive favors Chinatown. "
            "Only the Social gap is significant (Mann–Whitney p < 0.001).",
            transform=ax.transAxes, fontsize=8.5, color=MUTED)
    fig.savefig(FIG / "neighborhood_comparison.png", dpi=180, bbox_inches="tight")
    plt.close(fig)


def fig_coverage(pts):
    """Data equity applies to the tool too: when was each place last photographed?"""
    yr = pts.pano_date.str[:4].astype(int)
    fig, ax = plt.subplots(figsize=(8, 3.2))
    counts = yr.value_counts().sort_index()
    ax.bar(counts.index, counts.values, color=["#1f6f4a" if y >= 2024 else "#c98bb0" for y in counts.index])
    share = (yr >= 2024).mean()
    ax.set_title("How old is the street we are measuring?", loc="left", fontsize=12, fontweight="bold", pad=24)
    ax.xaxis.set_major_locator(plt.MultipleLocator(2))
    ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{int(v)}"))
    ax.text(0, 1.03, f"capture year of the panorama at each sampling point · {share:.0%} from 2024–2026; "
            f"oldest {yr.min()}", transform=ax.transAxes, fontsize=9, color=MUTED, va="bottom")
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
    ax.set_ylabel("points")
    fig.savefig(FIG / "imagery_age.png", dpi=180, bbox_inches="tight")
    plt.close(fig)


def main():
    bg, pts, nb, lisa = load()
    fig_hero(pts, nb)
    fig_maps(bg, nb)
    fig_lisa(lisa, nb)
    fig_tradeoff(bg)
    fig_compare(bg)
    fig_coverage(pts)
    print("figures ->", FIG)


if __name__ == "__main__":
    main()
