"""Small helpers to draw UML activity and sequence diagrams with matplotlib.

Shared by the diagram scripts of laboratory works 3 to 5.
"""

from itertools import pairwise
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Polygon, Rectangle

plt.rcParams["font.family"] = "DejaVu Sans"
FONT = 9


def canvas(width: float, height: float):
    fig, ax = plt.subplots(figsize=(width, height))
    ax.set_xlim(0, width)
    ax.set_ylim(0, height)
    ax.axis("off")
    return fig, ax


def save(fig, path: Path) -> None:
    fig.savefig(path, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(path)


# ------------------------------------------------------------------ activity


def start(ax, x, y):
    ax.add_patch(Circle((x, y), 0.18, color="black"))
    return (x, y - 0.18), (x, y + 0.18)


def end(ax, x, y):
    ax.add_patch(Circle((x, y), 0.22, fill=False, lw=1.4))
    ax.add_patch(Circle((x, y), 0.13, color="black"))
    return (x, y + 0.22)


def action(ax, x, y, text, width=3.6, height=0.62):
    ax.add_patch(
        FancyBboxPatch(
            (x - width / 2, y - height / 2),
            width,
            height,
            boxstyle="round,pad=0.02,rounding_size=0.2",
            fc="white",
            ec="black",
            lw=1.1,
        )
    )
    ax.text(x, y, text, ha="center", va="center", fontsize=FONT)
    return {
        "top": (x, y + height / 2),
        "bottom": (x, y - height / 2),
        "left": (x - width / 2, y),
        "right": (x + width / 2, y),
    }


def decision(ax, x, y, text="", size=0.42):
    ax.add_patch(
        Polygon(
            [(x, y + size), (x + size * 1.4, y), (x, y - size), (x - size * 1.4, y)],
            closed=True,
            fc="white",
            ec="black",
            lw=1.1,
        )
    )
    if text:
        ax.text(
            x + size * 1.6, y + size * 0.6, text, fontsize=FONT - 0.5, style="italic", va="bottom"
        )
    return {
        "top": (x, y + size),
        "bottom": (x, y - size),
        "left": (x - size * 1.4, y),
        "right": (x + size * 1.4, y),
    }


def bar(ax, x, y, width=3.0):
    ax.add_patch(Rectangle((x - width / 2, y - 0.05), width, 0.1, color="black"))
    return {"top": (x, y + 0.05), "bottom": (x, y - 0.05)}


def flow(ax, points, label=None, label_at=0, dashed=False, label_offset=(0.08, 0.05)):
    """Polyline with an arrow at the end; ``points`` are (x, y) tuples."""
    for a, b in pairwise(points[:-1]):
        ax.plot(
            [a[0], b[0]], [a[1], b[1]], color="black", lw=1.0, linestyle="--" if dashed else "-"
        )
    ax.add_patch(
        FancyArrowPatch(
            points[-2],
            points[-1],
            arrowstyle="-|>",
            mutation_scale=11,
            lw=1.0,
            color="black",
            shrinkA=0,
            shrinkB=0,
            linestyle="--" if dashed else "-",
        )
    )
    if label:
        a, b = points[label_at], points[label_at + 1]
        ax.text(
            (a[0] + b[0]) / 2 + label_offset[0],
            (a[1] + b[1]) / 2 + label_offset[1],
            label,
            fontsize=FONT - 0.5,
            style="italic",
        )


def lane_title(ax, x, y, text):
    ax.text(x, y, text, ha="center", va="center", fontsize=FONT + 1, weight="bold")


def note(ax, x, y, text, width=3.4, height=0.9):
    ax.add_patch(Rectangle((x, y), width, height, fc="#ffffff", ec="black", lw=0.8))
    ax.text(x + 0.1, y + height / 2, text, va="center", fontsize=FONT - 1)


# ------------------------------------------------------------------ sequence


class Sequence:
    """Lifelines placed left to right; messages go top to bottom."""

    def __init__(self, ax, participants, top, bottom, x0=1.2, step=2.8, box_width=2.4):
        self.ax = ax
        self.x = {}
        for index, (key, title) in enumerate(participants):
            x = x0 + index * step
            self.x[key] = x
            ax.add_patch(
                Rectangle(
                    (x - box_width / 2, top - 0.35), box_width, 0.7, fc="white", ec="black", lw=1.1
                )
            )
            ax.text(x, top, title, ha="center", va="center", fontsize=FONT - 0.5)
            ax.plot([x, x], [top - 0.35, bottom], color="black", lw=0.8, linestyle="--")

    def activation(self, key, y_from, y_to):
        x = self.x[key]
        self.ax.add_patch(
            Rectangle(
                (x - 0.08, y_to), 0.16, y_from - y_to, fc="#e8e8e8", ec="black", lw=0.8, zorder=3
            )
        )

    def message(self, src, dst, y, text, reply=False):
        x1, x2 = self.x[src], self.x[dst]
        if src == dst:
            self.ax.plot([x1 + 0.08, x1 + 0.6, x1 + 0.6], [y, y, y - 0.3], color="black", lw=0.9)
            self.ax.add_patch(
                FancyArrowPatch(
                    (x1 + 0.6, y - 0.3),
                    (x1 + 0.1, y - 0.3),
                    arrowstyle="-|>",
                    mutation_scale=9,
                    lw=0.9,
                    color="black",
                )
            )
            self.ax.text(x1 + 0.7, y - 0.1, text, fontsize=FONT - 1, va="center")
            return
        offset = 0.08 if x2 > x1 else -0.08
        self.ax.add_patch(
            FancyArrowPatch(
                (x1 + offset, y),
                (x2 - offset, y),
                arrowstyle="-|>" if not reply else "->",
                mutation_scale=10,
                lw=0.9,
                color="black",
                linestyle="--" if reply else "-",
                zorder=4,
            )
        )
        self.ax.text((x1 + x2) / 2, y + 0.07, text, ha="center", va="bottom", fontsize=FONT - 1)

    def frame(self, label, x_from, x_to, y_top, y_bottom, guard=""):
        self.ax.add_patch(
            Rectangle((x_from, y_bottom), x_to - x_from, y_top - y_bottom, fill=False, lw=0.9)
        )
        self.ax.add_patch(
            Polygon(
                [
                    (x_from, y_top),
                    (x_from + 0.8, y_top),
                    (x_from + 0.8, y_top - 0.2),
                    (x_from + 0.7, y_top - 0.3),
                    (x_from, y_top - 0.3),
                ],
                closed=True,
                fc="white",
                ec="black",
                lw=0.9,
            )
        )
        self.ax.text(
            x_from + 0.08, y_top - 0.15, label, fontsize=FONT - 1, va="center", weight="bold"
        )
        if guard:
            self.ax.text(
                x_from + 0.9, y_top - 0.15, guard, fontsize=FONT - 1, va="center", style="italic"
            )

    def divider(self, x_from, x_to, y, guard):
        self.ax.plot([x_from, x_to], [y, y], color="black", lw=0.8, linestyle="--")
        self.ax.text(x_from + 0.1, y - 0.18, guard, fontsize=FONT - 1, style="italic")


# ------------------------------------------------------------------ use cases


def actor(ax, x, y, name):
    ax.add_patch(Circle((x, y + 0.55), 0.13, fill=False, lw=1.4))
    ax.plot([x, x], [y + 0.42, y + 0.05], color="black", lw=1.4)
    ax.plot([x - 0.25, x + 0.25], [y + 0.3, y + 0.3], color="black", lw=1.4)
    ax.plot([x, x - 0.2], [y + 0.05, y - 0.25], color="black", lw=1.4)
    ax.plot([x, x + 0.2], [y + 0.05, y - 0.25], color="black", lw=1.4)
    ax.text(x, y - 0.4, name, ha="center", va="top", fontsize=FONT + 0.5)


def use_case(ax, x, y, text, width=4.0, height=0.62):
    from matplotlib.patches import Ellipse

    ax.add_patch(Ellipse((x, y), width, height, fc="white", ec="black", lw=1.1))
    ax.text(x, y, text, ha="center", va="center", fontsize=FONT - 0.3)
    return {"left": (x - width / 2, y), "right": (x + width / 2, y),
            "top": (x, y + height / 2), "bottom": (x, y - height / 2)}


def association(ax, a, b):
    ax.plot([a[0], b[0]], [a[1], b[1]], color="black", lw=0.9)


def dependency(ax, a, b, label):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="->", mutation_scale=10, lw=0.9,
                                 linestyle="--", color="black"))
    ax.text((a[0] + b[0]) / 2 + 0.08, (a[1] + b[1]) / 2, label, fontsize=FONT - 1.5,
            style="italic")
