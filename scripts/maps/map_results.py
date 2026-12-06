"""Choropleths of the simulation results: a 2x2 panel and an animated day.

Reads results/parish_summary.csv and results/monday_hourly.csv, which
scripts/make_figures.jl writes from the Lisbon analyses, and writes
assets/results/lisbon_choropleths.png and assets/results/lisbon_day.gif.
"""
import os, sys, csv, io
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _env, style, map_base as mb
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, LogNorm, Normalize, to_rgb
from matplotlib.cm import ScalarMappable
from PIL import Image

RESULTS = os.path.join(_env.REPO, "results")
OUT = os.path.join(_env.ROOT, "results")
os.makedirs(OUT, exist_ok=True)


def read_csv(name):
    with open(os.path.join(RESULTS, name), encoding="utf-8") as f:
        return list(csv.DictReader(f))


def ramp(hex_, name):
    """White to the palette colour to a darker shade of it."""
    c, k = np.array(to_rgb(hex_)), np.array(to_rgb(style.INK))
    return LinearSegmentedColormap.from_list(name, ["#FFFFFF", hex_, tuple(0.45 * c + 0.55 * k)], N=256)


# Same diverging map as the commuting heatmap (Makie's reversed RdBu); 1x sits at the white centre.
PRESENCE = plt.get_cmap("RdBu_r")


def map_axes(fig, rect, x0, x1, y0, y1):
    ax = fig.add_axes(rect)
    ax.set_xlim(x0, x1); ax.set_ylim(y0, y1); ax.set_aspect("equal"); ax.axis("off")
    ax.add_patch(plt.Rectangle((x0, y0), x1 - x0, y1 - y0, facecolor=style.WATER, zorder=0))
    for _, g in mb.CONTEXT:
        style.draw_poly(ax, g, facecolor=style.LAND, edgecolor=style.LAND_EDGE, lw=0.6, zorder=1)
    return ax


def fill(ax, values, cmap, norm):
    for props, g in mb.PARISHES:
        style.draw_poly(ax, g, facecolor=cmap(norm(values[props["id"]])), edgecolor="white", lw=0.9, zorder=3)
    style.draw_poly(ax, mb.CITY, facecolor="none", edgecolor=style.INK, lw=1.0, zorder=5)


def label_extremes(ax, values, fmt, n_hi=2, n_lo=1):
    order = sorted(values, key=values.get)
    for pid in order[-n_hi:] + order[:n_lo]:
        g = next(g for p, g in mb.PARISHES if p["id"] == pid)
        p = g.representative_point()
        name = next(p_["name"] for p_, _ in mb.PARISHES if p_["id"] == pid)
        ax.text(p.x, p.y, f"{name}\n{fmt(values[pid])}", ha="center", va="center", fontsize=8.2,
                fontweight="semibold", color=style.INK, linespacing=1.1, zorder=7, path_effects=style.HALO)


def colorbar(fig, rect, cmap, norm, label, ticks=None, fmt=None):
    cax = fig.add_axes(rect)
    cb = fig.colorbar(ScalarMappable(norm=norm, cmap=cmap), cax=cax, orientation="horizontal")
    cb.outline.set_visible(False)
    cb.ax.tick_params(labelsize=8.5, colors=style.INK2, length=2)
    if ticks is not None:
        cb.set_ticks(ticks)
        if fmt:
            cb.set_ticklabels([fmt(t) for t in ticks])
    cb.set_label(label, fontsize=9, color=style.INK2, labelpad=3)


def panel_2x2():
    rows = read_csv("parish_summary.csv")
    v = {k: {r["id"]: float(r[k]) for r in rows} for k in
         ("peak_net_MW_per_km2", "pv_share_summer", "min_head_m")}
    v["density_13h"] = {r["id"]: float(r["people_13h"]) / float(r["area_km2"]) for r in rows}
    x0, x1, y0, y1 = mb.EXTENT
    y0 += 900  # trim some river south of the city
    aspect = (y1 - y0) / (x1 - x0)
    W = 15.0
    mw, mh = 0.47, 0.47 * W * aspect / 1.0
    H = 2 * mh + 2.6
    fig = plt.figure(figsize=(W, H), facecolor=style.PAPER)
    fig.text(0.03, 1 - 0.32 / H, "Lisbon, parish by parish", fontsize=22, fontweight="bold",
             family=style.DISPLAY, color=style.INK, va="top")
    fig.text(0.03, 1 - 0.80 / H, "Simulation output of the DyadCity Lisbon model "
             "(LisbonWinterWeek, January; LisbonSummerDay, July)", fontsize=11.5, color=style.INK2, va="top")
    panels = [
        ("density_13h", "Midday crowding: 13:00 on a January Monday", "people present per km²",
         ramp("#257DE0", "b"), Normalize(0, max(v["density_13h"].values()) * 1.02), lambda x: f"{x / 1e3:.1f}k /km²", None),
        ("peak_net_MW_per_km2", "Peak net electrical demand density", "MW per km² (January week maximum)",
         ramp("#F47230", "o"), Normalize(0, max(v["peak_net_MW_per_km2"].values()) * 1.02), lambda x: f"{x:.1f} MW/km²", None),
        ("pv_share_summer", "Rooftop PV share of demand, July Tuesday", "PV energy / (base + HVAC) energy",
         ramp("#F2A600", "y"), Normalize(min(v["pv_share_summer"].values()) * 0.98, max(v["pv_share_summer"].values()) * 1.02),
         lambda x: f"{100 * x:.2f} %", None),
        ("min_head_m", "Lowest water pressure head", "m above ground (January week minimum; service minimum 20 m)",
         ramp("#00B894", "g"), Normalize(20, max(v["min_head_m"].values()) * 1.02), lambda x: f"{x:.1f} m", None),
    ]
    top = 1 - 1.25 / H
    for k, (key, title, unit, cmap, norm, fmt, _) in enumerate(panels):
        col, row = k % 2, k // 2
        left = 0.025 + col * 0.49
        bottom = top - (row + 1) * (mh + 0.55) / H + 0.55 / H
        ax = map_axes(fig, [left, bottom, mw, mh / H], x0, x1, y0, y1)
        fill(ax, v[key], cmap, norm)
        label_extremes(ax, v[key], fmt)
        ax.text(0.02, 0.97, title, transform=ax.transAxes, fontsize=13, fontweight="bold", color=style.INK,
                va="top", path_effects=style.HALO, zorder=10)
        ticks = np.linspace(norm.vmin, norm.vmax, 5)
        tf = {"pv_share_summer": lambda t: f"{100 * t:.2f} %", "density_13h": lambda t: f"{t / 1e3:.0f}k"}.get(
            key, lambda t: f"{t:.2g}" if t < 10 else f"{t:.0f}")
        colorbar(fig, [left + 0.04, bottom + 0.06 / H * 2, mw * 0.42, 0.10 / H], cmap, norm, unit, ticks, tf)
    fig.text(0.5, 0.012, "Values: results/parish_summary.csv · " + style.ATTRIB, ha="center",
             fontsize=8.5, color=style.INK2)
    fig.savefig(os.path.join(OUT, "lisbon_choropleths.png"), dpi=170, facecolor=style.PAPER)
    plt.close(fig)
    print("wrote lisbon_choropleths")


def day_gif():
    rows = read_csv("monday_hourly.csv")
    hours = sorted({int(r["hour"]) for r in rows})
    pres = {h: {r["id"]: float(r["presence"]) for r in rows if int(r["hour"]) == h} for h in hours}
    net = {h: {r["id"]: float(r["net_MW_per_km2"]) for r in rows if int(r["hour"]) == h} for h in hours}
    pop = {r["id"]: float(r["population"]) for r in read_csv("parish_summary.csv")}
    area = {r["id"]: float(r["area_km2"]) for r in read_csv("parish_summary.csv")}
    people = {h: sum(pres[h][i] * pop[i] for i in pop) for h in hours}
    load = {h: sum(net[h][i] * area[i] for i in area) for h in hours}
    pnorm = LogNorm(0.2, 5.0)
    nmax = max(max(d.values()) for d in net.values())
    nnorm = Normalize(0, nmax)
    ncmap = ramp("#F47230", "o")
    x0, x1, y0, y1 = mb.EXTENT
    y0 += 900
    aspect = (y1 - y0) / (x1 - x0)
    W = 12.0
    mw = 0.485
    mh = mw * W * aspect
    H = mh + 1.55
    frames = []
    for h in hours:
        fig = plt.figure(figsize=(W, H), facecolor=style.PAPER)
        fig.text(0.02, 1 - 0.22 / H, "A Monday in Lisbon", fontsize=19, fontweight="bold",
                 family=style.DISPLAY, color=style.INK, va="top")
        fig.text(0.98, 1 - 0.16 / H, f"{h:02d}:00", fontsize=28, fontweight="bold", color=style.INK,
                 va="top", ha="right", family=style.DISPLAY)
        fig.text(0.02, 1 - 0.62 / H, "DyadCity simulation, January, hourly · city-wide: "
                 f"{people[h]:,.0f} people present, {load[h]:.0f} MW net load", fontsize=10.5,
                 color=style.INK2, va="top")
        for k, (vals, cmap, norm, title) in enumerate([
                (pres[h], PRESENCE, pnorm, "People present / residents"),
                (net[h], ncmap, nnorm, "Net electrical load (MW/km²)")]):
            left = 0.01 + k * 0.495
            ax = map_axes(fig, [left, 0.42 / H, mw, mh / H], x0, x1, y0, y1)
            fill(ax, vals, cmap, norm)
            ax.text(0.02, 0.97, title, transform=ax.transAxes, fontsize=11.5, fontweight="bold",
                    color=style.INK, va="top", path_effects=style.HALO, zorder=10)
            if k == 0:
                colorbar(fig, [left + 0.05, 0.62 / H, mw * 0.4, 0.09 / H], cmap, norm, "",
                         [0.2, 0.5, 1, 2, 5], lambda t: f"{t:g}×")
            else:
                colorbar(fig, [left + 0.05, 0.62 / H, mw * 0.4, 0.09 / H], cmap, norm, "",
                         np.linspace(0, nmax, 5), lambda t: f"{t:.0f}")
        fig.text(0.5, 0.06 / H, style.ATTRIB, ha="center", fontsize=7.5, color=style.INK2)
        buf = io.BytesIO()
        fig.savefig(buf, dpi=90, facecolor=style.PAPER, format="png")
        plt.close(fig)
        buf.seek(0)
        frames.append(Image.open(buf).convert("RGB"))
    # per-frame adaptive palettes: night blues and noon reds both keep their colours
    q = [f.convert("P", palette=Image.Palette.ADAPTIVE, colors=256) for f in frames]
    path = os.path.join(OUT, "lisbon_day.gif")
    q[0].save(path, save_all=True, append_images=q[1:], duration=600, loop=0, optimize=True)
    print("wrote lisbon_day.gif", os.path.getsize(path) // 1024, "KB")


if __name__ == "__main__":
    panel_2x2()
    day_gif()
