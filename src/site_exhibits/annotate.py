"""Callout-box + arrow placement helper.

Places a black-box label outside the map frame and arrows back to the parcel.
Picks the slot (bottom-left, bottom-right, top-left, top-right) that's farthest
from the parcel centroid so the arrow doesn't cross the parcel itself.
"""
from __future__ import annotations

from typing import Literal

from matplotlib.axes import Axes
from shapely.geometry.base import BaseGeometry

from . import config


_Slot = Literal["bl", "br", "tl", "tr"]


def _slot_xy(ax: Axes, slot: _Slot) -> tuple[float, float, str, str]:
    """Return (x_axes_frac, y_axes_frac, ha, va) for the label slot."""
    if slot == "bl":
        return 0.08, -0.08, "left", "top"
    if slot == "br":
        return 0.92, -0.08, "right", "top"
    if slot == "tl":
        return 0.08, 1.08, "left", "bottom"
    return 0.92, 1.08, "right", "bottom"


def _best_slot(ax: Axes, geom: BaseGeometry, used: set[_Slot]) -> _Slot:
    """Pick the slot farthest from the geom's centroid in axes coords."""
    cx, cy = geom.centroid.x, geom.centroid.y
    xmin, xmax = ax.get_xlim()
    ymin, ymax = ax.get_ylim()
    fx = (cx - xmin) / (xmax - xmin) if xmax > xmin else 0.5
    fy = (cy - ymin) / (ymax - ymin) if ymax > ymin else 0.5

    candidates: list[_Slot] = ["bl", "br", "tl", "tr"]
    # Prefer slots in the opposite quadrant from the parcel.
    preferred_x = "r" if fx < 0.5 else "l"
    preferred_y = "t" if fy < 0.5 else "b"
    preferred: _Slot = f"{preferred_y}{preferred_x}"  # type: ignore[assignment]

    order = [preferred] + [c for c in candidates if c != preferred]
    for slot in order:
        if slot not in used:
            return slot
    return preferred  # all taken; reuse


def callout(
    ax: Axes,
    geom: BaseGeometry,
    text: str,
    *,
    used_slots: set[_Slot] | None = None,
) -> _Slot:
    """Draw a SUBJECT-PROPERTY-style callout pointing at geom from outside the axes."""
    used = used_slots if used_slots is not None else set()
    slot = _best_slot(ax, geom, used)
    used.add(slot)

    xf, yf, ha, va = _slot_xy(ax, slot)
    text_kw = dict(config.CALLOUT_TEXT_KW)
    text_kw["ha"] = ha
    text_kw["va"] = va

    ax.annotate(
        text,
        xy=(geom.centroid.x, geom.centroid.y),
        xycoords="data",
        xytext=(xf, yf),
        textcoords="axes fraction",
        bbox=config.CALLOUT_BOX,
        arrowprops=config.CALLOUT_ARROW,
        **text_kw,
    )
    return slot
