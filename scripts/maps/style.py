"""Shared look for every dyad-city figure: fonts, palette, map furniture, export."""
import os, json
import _env
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm, patheffects as pe
from matplotlib.patches import Polygon as MplPolygon, FancyArrow
from shapely.geometry import shape
import geo

FONT_DIR = os.path.join(_env.ROOT, "raw", "fonts", "inter", "extras", "ttf")
# Inter is optional: without assets/raw/fonts the figures fall back to DejaVu Sans.
HAVE_INTER = os.path.isdir(FONT_DIR)
if HAVE_INTER:
    for f in ("Inter-Regular", "Inter-Medium", "Inter-SemiBold", "Inter-Bold", "Inter-Italic",
              "InterDisplay-Bold", "InterDisplay-SemiBold", "InterDisplay-Light"):
        fm.fontManager.addfont(os.path.join(FONT_DIR, f + ".ttf"))
DISPLAY = "Inter Display" if HAVE_INTER else "DejaVu Sans"
plt.rcParams.update({"font.family": "Inter" if HAVE_INTER else "DejaVu Sans", "svg.fonttype": "path",
                     "svg.hashsalt": "dyad-city", "path.simplify": True})

INK = "#1D2433"
INK2 = "#5B6475"
PAPER = "#F7F5F0"
WATER = "#D9E6EE"
LAND = "#ECE8E1"
LAND_EDGE = "#CFC9BF"

ZONE_COLORS = {  # validated pairwise for the zones that touch on the map
    "Centro Histórico": "#F47230",
    "Centro": "#257DE0",
    "Ocidental": "#00B894",
    "Oriental": "#EE7FAC",
    "Norte": "#F2A600",
}
ZONE_LABELS = {"Centro": "Centro / Avenidas Novas"}
METRO = {"Azul": "#4E84C4", "Amarela": "#F9B800", "Verde": "#00A88F", "Vermelha": "#E4003A"}

ATTRIB = ("Boundaries & Metro: © OpenStreetMap contributors (ODbL) · "
          "Projection: ETRS89 / PT-TM06 (EPSG:3763) · dyad-city")

HALO = [pe.withStroke(linewidth=3, foreground="white", alpha=0.9)]


def read(path):
    with open(os.path.join(_env.ROOT, path), encoding="utf-8") as f:
        return json.load(f)


def features_m(path):
    return [(f["properties"], geo.to_m(shape(f["geometry"]))) for f in read(path)["features"]]


def polys(g):
    return list(g.geoms) if hasattr(g, "geoms") else [g]


def draw_poly(ax, g, **kw):
    for p in polys(g):
        if p.geom_type != "Polygon":
            continue
        ax.add_patch(MplPolygon(list(p.exterior.coords), closed=True, **kw))


def draw_line(ax, g, **kw):
    for l in polys(g):
        if l.geom_type in ("LineString", "LinearRing"):
            x, y = l.xy
            ax.plot(x, y, solid_capstyle="round", solid_joinstyle="round", **kw)


def north_arrow(ax, x, y, size, color=INK):
    """Arrow pointing to grid north at axes-fraction (x, y)."""
    ax.annotate("", xy=(x, y + size), xytext=(x, y), xycoords="axes fraction",
                arrowprops=dict(arrowstyle="-|>,head_width=0.45,head_length=0.9", lw=2, color=color))
    ax.text(x, y + size + 0.012, "N", transform=ax.transAxes, ha="center", va="bottom",
            fontsize=12, fontweight="bold", color=color)


def scale_bar(ax, x0, y0, km=2, color=INK, bg="white"):
    """Scale bar in data units (metres) starting at data coords (x0, y0)."""
    seg = 1000 * km / 2
    for i in range(2):
        ax.add_patch(matplotlib.patches.Rectangle((x0 + i * seg, y0), seg, 90, lw=1,
                     edgecolor=color, facecolor=color if i == 0 else bg, zorder=20))
    for i, lab in enumerate(["0", f"{km/2:g}", f"{km:g} km"]):
        ax.text(x0 + i * seg, y0 + 180, lab, ha="center", va="bottom", fontsize=9, color=color, zorder=20)


def save(fig, name, dpi_png=200, facecolor=None):
    out = _env.ROOT
    kw = dict(facecolor=facecolor or fig.get_facecolor())
    fig.savefig(os.path.join(out, name + ".svg"), **kw)
    fig.savefig(os.path.join(out, name + ".png"), dpi=dpi_png, **kw)
    plt.close(fig)
    print("wrote", name)
