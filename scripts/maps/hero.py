"""lisbon_hero.png: dark README banner with glowing parishes, Metro lines and the parish graph."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _env, style, map_base as mb, geo
import numpy as np
import matplotlib.pyplot as plt
from shapely.geometry import Point

BG = "#0A0F1E"
GLOW = "#5CE1E6"
LINES = style.features_m("data/lisbon_metro_lines.geojson")
STATIONS = style.features_m("data/lisbon_metro_stations.geojson")
ADJ = style.read("parish_adjacency.json")
CEN = style.read("parish_centroids.json")


def glow_line(ax, g, color, width, z, layers=6, core=None, alpha=0.95, halo=0.05):
    for i in range(layers, 0, -1):
        style.draw_line(ax, g, color=color, lw=width + i * 2.2, alpha=halo, zorder=z)
    style.draw_line(ax, g, color=core or color, lw=width, alpha=alpha, zorder=z + 1)


def main():
    W, H = 16, 6
    fig = plt.figure(figsize=(W, H), facecolor=BG)
    bg = fig.add_axes([0, 0, 1, 1]); bg.axis("off")
    # soft radial vignette behind the map
    yy, xx = np.mgrid[0:1:300j, 0:1:800j]
    r = np.sqrt(((xx - 0.72) * 2.4) ** 2 + ((yy - 0.5) * 1.1) ** 2)
    bg.imshow(np.clip(1 - r, 0, 1) ** 2, extent=(0, 1, 0, 1), cmap=plt.matplotlib.colors.LinearSegmentedColormap
              .from_list("v", [BG, "#13284A"]), aspect="auto", zorder=0)
    bg.set_xlim(0, 1); bg.set_ylim(0, 1)
    # faint dot grid
    gx, gy = np.meshgrid(np.linspace(0.01, 0.99, 80), np.linspace(0.02, 0.98, 30))
    bg.scatter(gx, gy, s=0.8, color="#2A3A5C", alpha=0.6, zorder=1, lw=0)

    minx, miny, maxx, maxy = mb.CITY.bounds
    pad = 500
    mh = (maxy - miny) + 2 * pad
    ax = fig.add_axes([0.5, 0.0, 0.5, 1.0])
    span_x = mh * (0.5 * W) / H
    cx = (minx + maxx) / 2
    ax.set_xlim(cx - span_x / 2, cx + span_x / 2); ax.set_ylim(miny - pad, maxy + pad)
    ax.set_aspect("equal"); ax.axis("off"); ax.patch.set_alpha(0)

    for props, g in mb.PARISHES:
        style.draw_poly(ax, g, facecolor="#10213D", edgecolor="none", alpha=0.65, zorder=2)
        glow_line(ax, g.exterior if g.geom_type == "Polygon" else g.boundary, GLOW, 0.6, 3, layers=3,
                  core="#7FD9E0", alpha=0.55, halo=0.035)
    glow_line(ax, mb.CITY.exterior, GLOW, 1.6, 5, layers=7, core="#D8FDFF")
    xy = {k: (lambda p: (p.x, p.y))(geo.to_m(Point(v["centroid"][1], v["centroid"][0]))) for k, v in CEN.items()}
    for a, nb in ADJ.items():
        for b in nb:
            if a < b:
                ax.plot(*zip(xy[a], xy[b]), color="#8FB8FF", lw=0.6, alpha=0.35, zorder=6, ls=(0, (2, 2)))
    for x, y in xy.values():
        ax.plot(x, y, "o", ms=9, color="#8FB8FF", alpha=0.12, zorder=6)
        ax.plot(x, y, "o", ms=3, color="#CFE0FF", alpha=0.8, zorder=6)
    for ref in ["Vermelha", "Verde", "Amarela", "Azul"]:
        for props, g in LINES:
            if props["line"] == ref:
                glow_line(ax, g, style.METRO[ref], 3.0, 8, layers=7, halo=0.07)
    for props, g in STATIONS:
        ax.plot(g.x, g.y, "o", ms=3.4, mfc=BG, mec="white", mew=1.0, zorder=10)

    title = fig.text(0.055, 0.56, "dyad-city", fontsize=56, fontweight="bold", family=style.DISPLAY,
                     color="white", va="baseline")
    fig.canvas.draw()
    x1 = title.get_window_extent().transformed(fig.transFigure.inverted()).x1
    fig.text(x1 + 0.008, 0.56, "· Lisbon", fontsize=56, fontweight="light", family=style.DISPLAY,
             color=GLOW, va="baseline")
    fig.text(0.057, 0.44, "A smart-city digital twin in Dyad", fontsize=19, color="#C9D3E6", va="baseline")
    chips = ["Power", "Water", "Buildings", "Solar PV", "Mobility", "Waste"]
    x = 0.057
    for c in chips:
        tx = fig.text(x, 0.29, c, fontsize=11.5, color="#DCE6F7", va="center",
                      bbox=dict(boxstyle="round,pad=0.45,rounding_size=0.8", fc="#14213D", ec="#2E4A7A", lw=1))
        fig.canvas.draw()
        bb = tx.get_window_extent().transformed(fig.transFigure.inverted())
        x = bb.x1 + 0.016
    fig.text(0.057, 0.17, "24 freguesias · 4 Metro lines · one acausal model", fontsize=11, color="#7F8BA3")
    fig.text(0.99, 0.02, "Map data © OpenStreetMap contributors (ODbL)", fontsize=8, color="#5D6A85", ha="right")
    out = _env.ROOT
    fig.savefig(os.path.join(out, "lisbon_hero.png"), dpi=100, facecolor=BG)
    fig.savefig(os.path.join(out, "lisbon_hero@2x.png"), dpi=200, facecolor=BG)
    fig.savefig(os.path.join(out, "lisbon_hero.svg"), facecolor=BG)
    plt.close(fig)
    print("wrote hero")


if __name__ == "__main__":
    main()
