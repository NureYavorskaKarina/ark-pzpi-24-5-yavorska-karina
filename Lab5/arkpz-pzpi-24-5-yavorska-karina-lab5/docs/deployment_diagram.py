"""UML deployment diagram of AquaZone. Run: python3 docs/deployment_diagram.py"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, Polygon, Rectangle

plt.rcParams["font.family"] = "DejaVu Sans"
OUT = Path(__file__).resolve().parent
DEPTH = 0.28


def node(ax, x0, y0, x1, y1, title, fill="white", lw=1.4):
    """UML node: a box with a visible top and right side."""
    ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fill=True, fc=fill, ec="black", lw=lw))
    top = [(x0, y1), (x0 + DEPTH, y1 + DEPTH), (x1 + DEPTH, y1 + DEPTH), (x1, y1)]
    side = [(x1, y0), (x1 + DEPTH, y0 + DEPTH), (x1 + DEPTH, y1 + DEPTH), (x1, y1)]
    ax.add_patch(Polygon(top, closed=True, fc="#eeeeee", ec="black", lw=lw))
    ax.add_patch(Polygon(side, closed=True, fc="#dddddd", ec="black", lw=lw))
    ax.text((x0 + x1) / 2, y1 - 0.22, title, ha="center", va="top", fontsize=9)


def box(ax, x0, y0, x1, y1, text, dashed=False):
    ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fill=True, fc="white", ec="black",
                           lw=1.1, ls="--" if dashed else "-"))
    ax.text((x0 + x1) / 2, (y0 + y1) / 2, text, ha="center", va="center", fontsize=8.5)


def link(ax, a, b, label="", dashed=False, offset=(0, 0.18), arrow=True):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>" if arrow else "-", mutation_scale=12,
                                 lw=1.1, ls="--" if dashed else "-", color="black"))
    if label:
        ax.text((a[0] + b[0]) / 2 + offset[0], (a[1] + b[1]) / 2 + offset[1], label,
                ha="center", va="bottom", fontsize=8, style="italic",
                bbox={"fc": "white", "ec": "none", "pad": 0.5})


def main() -> None:
    fig, ax = plt.subplots(figsize=(19, 11.5))
    ax.set_xlim(0, 19)
    ax.set_ylim(0, 11.8)
    ax.axis("off")

    # clients
    node(ax, 0.4, 8.1, 4.6, 10.6, "«device»\nКомп’ютер користувача")
    box(ax, 0.9, 8.4, 4.1, 9.4, "Вебоглядач:\nSwagger UI, вебклієнт")
    node(ax, 0.4, 4.4, 4.6, 6.9, "«device»\nСмартфон техніка")
    box(ax, 0.9, 4.7, 4.1, 5.7, "«artifact»\nмобільний застосунок")
    node(ax, 0.4, 0.5, 4.6, 3.4, "«device»\nESP32 DevKit")
    box(ax, 0.9, 0.8, 4.1, 2.1, "«artifact»\nfirmware.bin\n(aquazone_core)")

    # server
    node(ax, 6.0, 0.4, 18.0, 11.0,
         "«device» Сервер Linux\n«executionEnvironment» Docker Engine, Docker Compose", fill="#fbfbfb")
    box(ax, 9.6, 9.0, 13.6, 9.8, "«volume» app-data: /data\nсертифікати, резервні копії", dashed=True)
    box(ax, 6.6, 5.6, 10.6, 8.2, "«container» nginx:1.27\n:443 TLS 1.2, 1.3\n:80 переспрямування\nобмеження входу\nмережа frontend")
    box(ax, 12.0, 5.6, 16.0, 8.2, "«container» aquazone-api\nFastAPI, uvicorn :8000\nпланувальник, аналіз\nаномалій, агрегати\nмережі frontend і backend")
    box(ax, 12.0, 1.0, 16.0, 3.6, "«container» mongo:8.0\n:27017, автентифікація\nSCRAM\nмережа backend (internal)")
    box(ax, 6.6, 1.0, 10.6, 3.6, "«container»\naquazone-node-sim\n(профіль demo)\nмережа frontend")
    box(ax, 16.4, 1.7, 17.7, 2.9, "«volume»\nmongo-data", dashed=True)

    # links
    link(ax, (4.6, 9.2), (6.6, 7.6), "HTTPS :8443", offset=(0, 0.25))
    link(ax, (4.6, 2.6), (6.6, 6.0), "HTTPS :8443\nX-Device-Token", offset=(-0.35, 0.1))
    link(ax, (2.5, 4.4), (2.5, 3.4 + DEPTH), "BLE, сполучення\nз паролем", offset=(0, -0.45))
    link(ax, (10.6, 6.9), (12.0, 6.9), "HTTP :8000", offset=(0, 0.1))
    link(ax, (10.6, 2.3), (12.0, 5.9), "HTTP :8000", offset=(-0.25, 0))
    link(ax, (14.0, 5.6), (14.0, 3.6), "MongoDB :27017", offset=(0, -0.2))
    link(ax, (14.0, 8.2), (12.6, 9.0), "", dashed=True, arrow=False)
    link(ax, (8.6, 8.2), (10.4, 9.0), "лише читання", dashed=True, arrow=False, offset=(-0.6, 0.05))
    link(ax, (16.0, 2.3), (16.4, 2.3), "", dashed=True, arrow=False)

    fig.savefig(OUT / "deployment.png", dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    main()
