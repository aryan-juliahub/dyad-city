"""architecture.svg/png: layered view from the city model down to the Dyad standard library."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _env, style
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, PathPatch
from matplotlib.path import Path

INK, INK2 = style.INK, style.INK2
CONN = {"pin": "#257DE0", "water": "#00B894", "mobility": "#E25C9A", "waste": "#9C7A3C",
        "heat": "#F47230", "signal": "#6A4CE2"}
MONO = "Menlo"


def card(ax, x, y, w, h, fc="white", ec="#D9D4CA", lw=1.2, accent=None, r=1.2, z=3):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={r}",
                                fc=fc, ec=ec, lw=lw, zorder=z))
    if accent:
        ax.add_patch(FancyBboxPatch((x, y + h - 0.9), w, 0.9, boxstyle=f"round,pad=0,rounding_size=0.45",
                                    fc=accent, ec="none", zorder=z + 1))


def curve(ax, p0, p1, color, lw=1.6, alpha=0.8, z=2):
    (x0, y0), (x1, y1) = p0, p1
    my = (y0 + y1) / 2
    path = Path([(x0, y0), (x0, my), (x1, my), (x1, y1)], [Path.MOVETO, Path.CURVE4, Path.CURVE4, Path.CURVE4])
    ax.add_patch(PathPatch(path, fc="none", ec=color, lw=lw, alpha=alpha, zorder=z, capstyle="round"))


def band(ax, y, h, n, title, sub, note=""):
    ax.add_patch(FancyBboxPatch((1, y), 98, h, boxstyle="round,pad=0,rounding_size=1.5",
                                fc="#EFECE6", ec="none", zorder=0))
    ax.add_patch(plt.Circle((4.2, y + h - 2.6), 1.45, fc=INK, ec="none", zorder=4))
    ax.text(4.2, y + h - 2.62, str(n), ha="center", va="center", color="white", fontsize=12,
            fontweight="bold", zorder=5)
    ax.text(6.6, y + h - 2.0, title, fontsize=13, fontweight="bold", color=INK, va="center")
    ax.text(6.6, y + h - 4.0, sub, fontsize=9.5, color=INK2, va="center", family=MONO if "component" in sub else None)
    if note:
        ax.text(6.6, y + h - 5.6, note, fontsize=8.6, color=INK2, va="top", linespacing=1.45)


def main():
    fig = plt.figure(figsize=(16, 11.2), facecolor=style.PAPER)
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, 100); ax.set_ylim(0, 70); ax.axis("off")
    ax.text(2, 67.3, "DyadCity architecture", fontsize=24, fontweight="bold", family=style.DISPLAY,
            color=INK, va="center")
    ax.text(2, 64.9, "One acausal model: the city composes parishes, parishes compose subsystems, "
            "subsystems meet through typed Dyad connectors.", fontsize=11.5, color=INK2, va="center")

    # ---- layer geometry (y, h) ---------------------------------------------
    L1, L2, L3, L4, L5 = (53.2, 9.6), (40.0, 11.4), (26.2, 12.0), (12.8, 11.6), (1.0, 10.0)
    titles = [("City model", "component Lisbon"), ("Parish components", "component Parish · ×24"),
              ("Subsystems", "per-parish domain models"), ("Dyad connectors", "typed ports: what may connect to what"),
              ("Dyad libraries", "stdlib + DyadCity connectors")]
    notes = ["generated from data/lisbon.json;\ncity-wide balances out",
             "54 adjacency edges, each a\nPowerFeeder + WaterMain +\nMobilityRoad; 20 Metro links",
             "the same blocks in every\nparish, parameterised from\nINE / DGEG / EPAL data",
             "potential + flow variables;\nconnected ports balance\n(Σ flow = 0, equal potential)",
             "Pin, HeatPort and signals from\nthe stdlib; three domain ports\ndefined in this library"]
    for i, ((y, h), (t, s), nt) in enumerate(zip([L1, L2, L3, L4, L5], titles, notes)):
        band(ax, y, h, i + 1, t, s, nt)
    X0, X1 = 24, 97.5  # content column

    # ---- 1 city ---------------------------------------------------------------
    y, h = L1
    cx, cw = 27, 67
    card(ax, cx, y + 1.3, cw, h - 2.6, accent=INK)
    ax.text(cx + cw / 2, y + h - 3.6, "Lisbon", ha="center", fontsize=17, fontweight="bold", color=INK,
            family=style.DISPLAY, va="center")
    ax.text(cx + cw / 2, y + 3.1, "LisbonClimate · 6 PowerSubstation · 2 WaterSource → 5 WaterReservoir · 6 MobilityGateway · WasteTreatmentPlant",
            ha="center", fontsize=9.5, color=INK2, va="center")

    # ---- 2 parishes -------------------------------------------------------------
    y, h = L2
    names = ["Santa Maria Maior", "Arroios", "Avenidas Novas", "Alvalade", "Lumiar", "Belém", "Parque das Nações"]
    n = len(names) + 1
    gap, w = 1.2, (X1 - X0 - 1.2 * n) / n
    py, ph = y + 1.4, 5.8
    pcs = []
    for i in range(n):
        x = X0 + i * (w + gap)
        last = i == n - 1
        card(ax, x, py, w, ph, fc="#FFFFFF" if not last else "#F7F5F0", ec="#C9C2B6",
             accent=None if last else "#8A93A6")
        ax.text(x + w / 2, py + ph / 2 - 0.3, "+17 more" if last else names[i], ha="center", va="center",
                fontsize=(8.6 if len(names[i]) > 15 else 9.6) if not last else 10, fontweight="semibold" if not last else "normal",
                color=INK if not last else INK2, wrap=True)
        pcs.append((x, x + w))
        if 0 < i < n:
            ax.plot([x - gap, x], [py + ph / 2 - 0.3] * 2, color=INK, lw=2.2, zorder=2)
    for (a, b) in pcs:
        curve(ax, (cx + cw / 2, L1[0] + 1.3), ((a + b) / 2, py + ph), INK, lw=1.1, alpha=0.3)

    # ---- 3 subsystems --------------------------------------------------------------
    y, h = L3
    subs = [("Power", "PowerDemandProfile\nPowerParishLoad", ["pin", "signal"]),
            ("Water", "WaterParishDemand\nWaterReservoir", ["water"]),
            ("Buildings", "BuildingStock\n(RC thermal network)", ["heat", "signal"]),
            ("Solar PV", "RooftopPV\nSolarBattery", ["signal"]),
            ("Mobility", "MobilityDistrict", ["mobility"]),
            ("Waste", "WasteGeneration", ["waste"])]
    n = len(subs)
    gap, w = 1.6, (X1 - X0 - 1.6 * (n - 1)) / n
    sy, sh = y + 1.4, 6.8
    sub_xy = []
    for i, (t, d, conns) in enumerate(subs):
        x = X0 + i * (w + gap)
        card(ax, x, sy, w, sh, accent=CONN[conns[0]])
        ax.text(x + w / 2, sy + sh - 2.4, t, ha="center", va="center", fontsize=11.2, fontweight="bold", color=INK)
        ax.text(x + w / 2, sy + sh - 4.0, d, ha="center", va="center", fontsize=7.8, color=INK2, family=MONO, linespacing=1.3)
        # port dots on the bottom edge, one per connector type used
        k = len(conns)
        for j, c in enumerate(conns):
            px = x + w / 2 + (j - (k - 1) / 2) * 2.2
            ax.add_patch(plt.Circle((px, sy + 0.95), 0.5, fc=CONN[c], ec="white", lw=1.2, zorder=6))
            sub_xy.append((px, sy, c))
    # parish -> subsystems (one representative parish fans out)
    a, b = pcs[0]
    for i in range(n):
        x = X0 + i * (w + gap) + w / 2
        curve(ax, ((a + b) / 2, py), (x, sy + sh), "#8A93A6", lw=1.2, alpha=0.55)

    # ---- 4 connectors ------------------------------------------------------------------
    y, h = L4
    conns = [("pin", "Pin", "electrical · stdlib", "v [V] · i [A]"),
             ("water", "WaterPort", "water · DyadCity", "h [m] · q [m³/s]"),
             ("mobility", "MobilityPort", "people · DyadCity", "ρ [1] · n [1/s]"),
             ("waste", "WastePort", "waste · DyadCity", "fill [1] · m [kg/s]"),
             ("heat", "HeatPort", "thermal · stdlib", "T [K] · Q [W]"),
             ("signal", "RealInput/Output", "signal · stdlib", "u · y")]
    n = len(conns)
    gap, w = 1.2, (X1 - X0 - 1.2 * (n - 1)) / n
    cy_, ch = y + 1.4, 6.6
    conn_x = {}
    for i, (k, name, dom, vars_) in enumerate(conns):
        x = X0 + i * (w + gap)
        card(ax, x, cy_, w, ch, ec=CONN[k], lw=1.6)
        ax.add_patch(plt.Circle((x + 2.0, cy_ + ch - 2.1), 0.85, fc=CONN[k], ec="white", lw=1.5, zorder=6))
        ax.text(x + 3.4, cy_ + ch - 2.1, name, fontsize=8.3 if len(name) > 12 else 9.4, fontweight="bold", color=INK, va="center",
                family=MONO)
        ax.text(x + 3.4, cy_ + ch - 4.0, dom, fontsize=8.4, color=INK2, va="center")
        ax.text(x + w - 1.0, cy_ + 1.3, vars_, fontsize=8.6, color=INK, va="center", ha="right")
        conn_x[k] = (x + w / 2, cy_ + ch, x, w)
    for px, py0, c in sub_xy:
        cxk, cyk, _, _ = conn_x[c]
        curve(ax, (px, py0 + 0.7), (cxk, cyk), CONN[c], lw=1.3, alpha=0.55)

    # ---- 5 stdlib ------------------------------------------------------------------------
    y, h = L5
    libs = [("ElectricalComponents", ["pin"]), ("DyadCity connectors", ["water", "mobility", "waste"]),
            ("ThermalComponents", ["heat"]), ("BlockComponents", ["signal"])]
    n = len(libs)
    gap, w = 1.4, (X1 - X0 - 1.4 * (n - 1)) / n
    ly, lh = y + 1.4, 3.8
    for i, (name, ks) in enumerate(libs):
        x = X0 + i * (w + gap)
        card(ax, x, ly, w, lh, fc=style.INK, ec="none", r=0.9)
        for j, k in enumerate(ks):
            ax.add_patch(plt.Circle((x + 1.4 + 1.2 * j, ly + lh / 2), 0.5, fc=CONN[k], ec="none", zorder=6))
            cxk, cyk, cxx, cw_ = conn_x[k]
            curve(ax, (cxk, cy_), (x + w / 2, ly + lh), CONN[k], lw=1.1, alpha=0.4)
        ax.text(x + 1.4 + 1.2 * len(ks), ly + lh / 2, name, fontsize=10, color="white", va="center",
                fontweight="medium")

    ax.text(98.8, 0.15, "DyadCity · generated by scripts/maps/architecture.py", fontsize=8, color=INK2, ha="right", va="bottom")
    style.save(fig, "architecture")


if __name__ == "__main__":
    main()
