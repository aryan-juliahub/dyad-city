"""lisbon_parish_graph.svg/png: parish adjacency graph drawn on the map."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _env, style, map_base as mb, geo
from shapely.geometry import Point
from matplotlib.lines import Line2D
from map_parishes import tint

ADJ = style.read("parish_adjacency.json")
CEN = style.read("parish_centroids.json")
ZONE = {p["id"]: p["zone"] for p, _ in mb.PARISHES}
SHORT = {"sao_domingos_de_benfica": "S. Domingos de Benfica", "parque_das_nacoes": "Parque das Nações",
         "santa_maria_maior": "Santa Maria Maior", "campo_de_ourique": "Campo de Ourique"}
# label offset in points relative to the node (dx, dy, ha)
OFF = {"santo_antonio": (0, 11, "center"), "misericordia": (-9, -9, "right"),
       "santa_maria_maior": (0, -13, "center"), "sao_vicente": (9, 4, "left"), "arroios": (-9, 6, "right"),
       "penha_de_franca": (9, -4, "left"), "estrela": (0, -12, "center"), "campo_de_ourique": (-9, 7, "right"),
       "parque_das_nacoes": (-9, 0, "right"), "beato": (9, -2, "left"), "areeiro": (9, 6, "left"),
       "avenidas_novas": (0, 11, "center"), "campolide": (-9, -8, "right")}


def main():
    fig, ax = mb.canvas()
    for props, g in mb.PARISHES:
        style.draw_poly(ax, g, facecolor=tint(style.ZONE_COLORS[props["zone"]], 0.22),
                        edgecolor="white", lw=1.4, zorder=3)
    style.draw_poly(ax, mb.CITY, facecolor="none", edgecolor="#9AA0A8", lw=1.1, zorder=4)
    xy = {k: (lambda p: (p.x, p.y))(geo.to_m(Point(v["centroid"][1], v["centroid"][0]))) for k, v in CEN.items()}
    for a, nbrs in ADJ.items():
        for b in nbrs:
            if a < b:
                ax.plot(*zip(xy[a], xy[b]), color="white", lw=4.2, zorder=5, solid_capstyle="round")
                ax.plot(*zip(xy[a], xy[b]), color=style.INK, lw=1.6, alpha=0.75, zorder=6,
                        solid_capstyle="round")
    for pid, (x, y) in xy.items():
        deg = len(ADJ[pid])
        ax.plot(x, y, "o", ms=10 + 1.6 * deg, mfc=style.ZONE_COLORS[ZONE[pid]], mec="white", mew=2, zorder=7)
        ax.text(x, y, str(deg), ha="center", va="center", fontsize=8, fontweight="bold", zorder=8,
                color="white" if ZONE[pid] == "Centro" else style.INK)
        dx, dy, ha = OFF.get(pid, (0, -13, "center"))
        ax.annotate(SHORT.get(pid, CEN[pid]["name"]), (x, y), xytext=(dx, dy), textcoords="offset points",
                    ha=ha, va="center", fontsize=8.4, fontweight="medium", color=style.INK,
                    path_effects=style.HALO, zorder=9)
    n_edges = sum(len(v) for v in ADJ.values()) // 2
    fig.text(0.035, 0.975, "Parish adjacency graph", fontsize=22, fontweight="bold", color=style.INK,
             family=style.DISPLAY, va="top")
    fig.text(0.035, 0.94, f"24 Parish components · {n_edges} connections between parishes that share a boundary",
             fontsize=11.5, color=style.INK2, va="top")
    handles = [Line2D([], [], marker="o", ls="", ms=11, mfc=c, mec="white", label=style.ZONE_LABELS.get(z, z))
               for z, c in style.ZONE_COLORS.items()]
    handles.append(Line2D([], [], color=style.INK, lw=1.6, alpha=0.75, label="Shared boundary (connector)"))
    leg = ax.legend(handles=handles, loc="lower right", bbox_to_anchor=(0.975, 0.11), frameon=True,
                    title="Node = parish centroid · number = degree", fontsize=10, title_fontsize=9.5,
                    borderpad=0.9, labelspacing=0.6)
    leg.get_frame().set(facecolor="white", edgecolor=style.LAND_EDGE, alpha=0.95)
    leg.get_title().set(fontweight="semibold", color=style.INK)
    x0, x1, y0, y1 = mb.EXTENT
    style.north_arrow(ax, 0.955, 0.86, 0.06)
    style.scale_bar(ax, x1 - 3200, y0 + 700, km=2)
    fig.text(0.5, 0.012, style.ATTRIB, ha="center", fontsize=8.5, color=style.INK2)
    style.save(fig, "lisbon_parish_graph")


if __name__ == "__main__":
    main()
