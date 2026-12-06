"""lisbon_metro.svg/png: the four Metro lines and their stations inside the municipality."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _env, style, map_base as mb, geo
from matplotlib.lines import Line2D
from shapely.geometry import shape, Point

LINES = style.features_m("data/lisbon_metro_lines.geojson")
STATIONS = style.features_m("data/lisbon_metro_stations.geojson")
ORDER = ["Vermelha", "Verde", "Amarela", "Azul"]  # draw order; Azul on top
TERMINI = {"Santa Apolónia", "Cais do Sodré", "Telheiras", "Rato", "Aeroporto"}
# label offsets in points (dx, dy, ha)
LAB = {
    "Santa Apolónia": (7, -2, "left"), "Cais do Sodré": (-7, -8, "right"), "Telheiras": (-7, 4, "right"),
    "Rato": (-7, -2, "right"), "Aeroporto": (0, -11, "center"), "Marquês de Pombal": (-8, 0, "right"),
    "Baixa-Chiado": (-8, 2, "right"), "Campo Grande": (8, 2, "left"), "Alameda": (7, -9, "left"),
    "Saldanha": (8, -4, "left"), "São Sebastião": (-8, 3, "right"), "Oriente": (8, -2, "left"),
    "Carnide": (-7, 0, "right"), "Pontinha": (-7, 0, "right"), "Entrecampos": (-8, 0, "right"),
    "Restauradores": (-8, 0, "right"), "Terreiro do Paço": (6, -9, "left"), "Rossio": (8, 2, "left"),
    "Lumiar": (-7, 0, "right"), "Ameixoeira": (-7, 0, "right"), "Roma": (8, 0, "left"),
    "Areeiro": (8, 0, "left"), "Chelas": (8, 0, "left"), "Olaias": (-8, 2, "right"),
    "Jardim Zoológico": (-8, 0, "right"), "Cidade Universitária": (-8, 0, "right"),
    "Moscavide": (0, 10, "center"), "Bela Vista": (8, 0, "left"), "Colégio Militar/Luz": (-8, 0, "right"),
    "Martim Moniz": (8, 0, "left"), "Cabo Ruivo": (5, -9, "left"), "Olivais": (8, 0, "left"),
    "Encarnação": (0, 10, "center"), "Laranjeiras": (8, 0, "left"), "Alto dos Moinhos": (0, -11, "center"),
    "Praça de Espanha": (-6, 7, "right"), "Parque": (-7, 0, "right"), "Picoas": (7, 0, "left"),
    "Avenida": (-7, 0, "right"), "Anjos": (8, 0, "left"), "Arroios": (8, 0, "left"),
    "Intendente": (8, 0, "left"), "Alvalade": (8, 0, "left"), "Quinta das Conchas": (8, 0, "left"),
    "Campo Pequeno": (-7, 0, "right"),
}
# where a line leaves the municipality: label text and offset (points) from the cut end
EXITS = {"Azul": ("to Amadora / Reboleira", (-10, -12), "right", lambda c: c[0]),
         "Amarela": ("to Odivelas", (-8, 8), "right", lambda c: -c[1])}


def main():
    fig, ax = mb.canvas()
    for props, g in mb.PARISHES:
        style.draw_poly(ax, g, facecolor="#E3E1DC", edgecolor="white", lw=1.2, zorder=3)
    style.draw_poly(ax, mb.CITY, facecolor="none", edgecolor="#9AA0A8", lw=1.1, zorder=4)
    for ref in ORDER:
        for props, g in LINES:
            if props["line"] == ref:
                style.draw_line(ax, g, color="white", lw=7.5, zorder=5)
                style.draw_line(ax, g, color=style.METRO[ref], lw=4.2, zorder=6)
    for props, g in STATIONS:
        inter = len(props["lines"]) > 1
        col = "white" if inter else style.METRO[props["lines"][0]]
        ax.plot(g.x, g.y, "o", ms=9.5 if inter else 6.2, mfc="white", mec=style.INK,
                mew=1.8 if inter else 1.4, zorder=8)
        name = props["name"]
        dx, dy, ha = LAB.get(name, (7, 0, "left"))
        bold = inter or name in TERMINI
        ax.annotate(name, (g.x, g.y), xytext=(dx, dy), textcoords="offset points", ha=ha, va="center",
                    fontsize=8.4 if bold else 7.4, fontweight="semibold" if bold else "normal",
                    color=style.INK if bold else "#3B4252", path_effects=style.HALO, zorder=9)
    for ref, (txt, (dx, dy), ha, key) in EXITS.items():
        g = next(g for p, g in LINES if p["line"] == ref)
        ends = [pt for l in style.polys(g) for pt in (l.coords[0], l.coords[-1])]
        x, y = min(ends, key=key)
        ax.annotate(txt, (x, y), xytext=(dx, dy), textcoords="offset points", ha=ha, fontsize=8,
                    color=style.INK2, fontstyle="italic", zorder=9, path_effects=style.HALO)
    fig.text(0.035, 0.975, "Lisbon Metro", fontsize=22, fontweight="bold", color=style.INK,
             family=style.DISPLAY, va="top")
    fig.text(0.035, 0.94, "4 lines · 45 stations inside the municipality (OSM route relations)",
             fontsize=11.5, color=style.INK2, va="top")
    handles = [Line2D([], [], color=style.METRO[r], lw=5, solid_capstyle="round", label=f"Linha {r}")
               for r in ["Azul", "Amarela", "Verde", "Vermelha"]]
    handles += [Line2D([], [], marker="o", ls="", ms=6.2, mfc="white", mec=style.INK, mew=1.4, label="Station"),
                Line2D([], [], marker="o", ls="", ms=9.5, mfc="white", mec=style.INK, mew=1.8, label="Interchange")]
    leg = ax.legend(handles=handles, loc="lower right", bbox_to_anchor=(0.975, 0.11), frameon=True,
                    title="Metropolitano de Lisboa", fontsize=10, title_fontsize=10.5, borderpad=0.9,
                    labelspacing=0.6, handlelength=2.0)
    leg.get_frame().set(facecolor="white", edgecolor=style.LAND_EDGE, alpha=0.95)
    leg.get_title().set(fontweight="semibold", color=style.INK)
    x0, x1, y0, y1 = mb.EXTENT
    style.north_arrow(ax, 0.955, 0.86, 0.06)
    style.scale_bar(ax, x1 - 3200, y0 + 700, km=2)
    fig.text(0.5, 0.012, style.ATTRIB, ha="center", fontsize=8.5, color=style.INK2)
    style.save(fig, "lisbon_metro")


if __name__ == "__main__":
    main()
