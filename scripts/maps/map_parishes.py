"""lisbon_parishes.svg/png: the 24 freguesias coloured by UIT zone."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _env, style, map_base as mb
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.colors import to_rgb

LABEL = {"sao_domingos_de_benfica": "São Domingos\nde Benfica", 
         "santa_maria_maior": "Santa Maria\nMaior", "campo_de_ourique": "Campo de\nOurique",
         "penha_de_franca": "Penha de\nFrança", "avenidas_novas": "Avenidas\nNovas",
         "santo_antonio": "Santo\nAntónio", "sao_vicente": "São\nVicente", "santa_clara": "Santa\nClara"}
# label anchor overrides (metres, EPSG:3763) and leader-line targets
POS = {"parque_das_nacoes": (-83740, -98400)}
ROT = {"parque_das_nacoes": 86}
LEADER = {}


def tint(hex_, a):
    r, g, b = to_rgb(hex_)
    return (1 - a + a * r, 1 - a + a * g, 1 - a + a * b)


def main():
    fig, ax = mb.canvas()
    for props, g in mb.PARISHES:
        c = style.ZONE_COLORS[props["zone"]]
        style.draw_poly(ax, g, facecolor=tint(c, 0.55), edgecolor="white", lw=1.4, zorder=3)
    for props, g in mb.PARISHES:
        style.draw_poly(ax, g, facecolor="none", edgecolor=tint(style.ZONE_COLORS[props["zone"]], 1.0),
                        lw=0.5, alpha=0.6, zorder=4)
    style.draw_poly(ax, mb.CITY, facecolor="none", edgecolor=style.INK, lw=1.3, zorder=5)
    for props, g in mb.PARISHES:
        pid = props["id"]
        p = g.representative_point() if not g.contains(g.centroid) else g.centroid
        x, y = POS.get(pid, (p.x, p.y))
        small = g.area < 2.0e6
        if pid in LEADER:
            tx, ty = LEADER[pid]
            ax.plot([tx, x], [ty, y], color=style.INK2, lw=0.7, zorder=6)
            ax.plot(tx, ty, "o", ms=2.5, color=style.INK, zorder=6)
        ax.text(x, y, LABEL.get(pid, props["name"]), ha="center", va="center", zorder=7,
                fontsize=8.6 if small else 10, fontweight="semibold", color=style.INK,
                linespacing=1.05, rotation=ROT.get(pid, 0), path_effects=style.HALO)
    x0, x1, y0, y1 = mb.EXTENT
    fig.text(0.035, 0.975, "Lisbon · 24 freguesias", fontsize=22, fontweight="bold", color=style.INK,
             family=style.DISPLAY, va="top")
    fig.text(0.035, 0.94, "Parishes grouped by Unidade de Intervenção Territorial (UIT)",
             fontsize=11.5, color=style.INK2, va="top")
    handles = [Patch(facecolor=tint(c, 0.55), edgecolor=c, lw=1, label=style.ZONE_LABELS.get(z, z))
               for z, c in style.ZONE_COLORS.items()]
    leg = ax.legend(handles=handles, loc="lower right", bbox_to_anchor=(0.975, 0.11), frameon=True,
                    title="Zone", fontsize=10, title_fontsize=10.5, borderpad=0.9, labelspacing=0.6,
                    handlelength=1.4, handleheight=1.1)
    leg.get_frame().set(facecolor="white", edgecolor=style.LAND_EDGE, alpha=0.95)
    leg.get_title().set(fontweight="semibold", color=style.INK)
    style.north_arrow(ax, 0.955, 0.86, 0.06)
    style.scale_bar(ax, x1 - 3200, y0 + 700, km=2)
    fig.text(0.5, 0.012, style.ATTRIB, ha="center", fontsize=8.5, color=style.INK2)
    style.save(fig, "lisbon_parishes")


if __name__ == "__main__":
    main()
