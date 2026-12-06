"""Common map canvas: water, neighbouring municipalities, city extent."""
import style
from shapely.ops import unary_union
import matplotlib.pyplot as plt

PARISHES = style.features_m("lisbon_parishes.geojson")
CONTEXT = style.features_m("data/context_municipalities.geojson")
CITY = unary_union([g for _, g in PARISHES])
minx, miny, maxx, maxy = CITY.bounds
PAD = 900
EXTENT = (minx - PAD, maxx + PAD, miny - 1600, maxy + PAD)  # extra room south for river + furniture

NEIGHBOUR_LABELS = {"Oeiras": (-95700, -104300), "Amadora": (-95500, -99200), "Odivelas": (-91300, -95750),
                    "Loures": (-85600, -95750), "Almada": (-91500, -109250)}


def canvas(width=12.0, water=style.WATER, land=style.LAND, edge=style.LAND_EDGE, labels=True,
           label_color=style.INK2, bg=style.PAPER, header=1.25, footer=0.45):
    """Map axes filling the width, with a header band (inches) for titles and a footer for credits."""
    x0, x1, y0, y1 = EXTENT
    h = width * (y1 - y0) / (x1 - x0)
    H = h + header + footer
    fig = plt.figure(figsize=(width, H), facecolor=bg)
    ax = fig.add_axes([0, footer / H, 1, h / H])
    ax.set_xlim(x0, x1); ax.set_ylim(y0, y1); ax.set_aspect("equal"); ax.axis("off")
    ax.add_patch(plt.Rectangle((x0, y0), x1 - x0, y1 - y0, facecolor=water, zorder=0))
    for props, g in CONTEXT:
        style.draw_poly(ax, g, facecolor=land, edgecolor=edge, lw=0.8, zorder=1)
    if labels:
        for n, (x, y) in NEIGHBOUR_LABELS.items():
            if x0 < x < x1 and y0 < y < y1:
                ax.text(x, y, n.upper(), fontsize=9, color=label_color, ha="center", va="center",
                        fontstyle="italic", alpha=0.8, zorder=2)
        ax.text(-87300, -108450, "Rio Tejo", fontsize=13, color="#7D9AAE", fontstyle="italic",
                ha="center", va="center", zorder=2)
    return fig, ax
