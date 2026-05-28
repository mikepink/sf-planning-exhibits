"""GeoDataFrame -> matplotlib Figure (parcel map, zoning map)."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Optional

import geopandas as gpd
import matplotlib.patheffects as path_effects
import matplotlib.pyplot as plt
from matplotlib.figure import Figure
from matplotlib.patches import Circle
from pyproj import Transformer

from . import config
from .annotate import callout


# 8.5 x 11" page; render a square map area + room for title and callouts.
FIG_SIZE = (8.5, 11.0)
# Leave room on the right for the zoning legend; callouts use bottom margin.
MAP_RECT = (0.06, 0.14, 0.74, 0.72)  # [left, bottom, width, height] in figure fraction


@dataclass
class SubjectHighlight:
    parcel: gpd.GeoDataFrame  # 1-row GDF (any CRS, will be reprojected)
    label: str = "SUBJECT PROPERTY"
    color: str = config.SUBJECT_FILL
    alpha: float = config.SUBJECT_ALPHA


def _setup_figure(title: str) -> tuple[Figure, plt.Axes]:
    fig = plt.figure(figsize=FIG_SIZE)
    ax = fig.add_axes(MAP_RECT)
    ax.set_axis_off()
    fig.text(0.5, 0.92, title, ha="center", va="center",
             fontsize=20, fontweight="bold", family="sans-serif")
    return fig, ax


def _set_view(ax: plt.Axes, context: gpd.GeoDataFrame, subject_geom) -> None:
    """Fit view to context bounds and lock aspect to 1:1 (true scale)."""
    minx, miny, maxx, maxy = context.total_bounds
    # Add a small pad so parcels at the edge aren't clipped.
    padx = (maxx - minx) * 0.04
    pady = (maxy - miny) * 0.04
    ax.set_xlim(minx - padx, maxx + padx)
    ax.set_ylim(miny - pady, maxy + pady)
    ax.set_aspect("equal", adjustable="box")


def _view_window(highlights: list[SubjectHighlight], buffer_ft: float) -> tuple[float, float, float, float]:
    """Square view window in projected coords, buffered around all highlights."""
    import pandas as pd
    proj = pd.concat([h.parcel.to_crs(config.PROJECTED_CRS) for h in highlights])
    minx, miny, maxx, maxy = proj.total_bounds
    minx -= buffer_ft
    miny -= buffer_ft
    maxx += buffer_ft
    maxy += buffer_ft
    # Square the box so map isn't distorted (matplotlib equal-aspect will pad).
    w, h = maxx - minx, maxy - miny
    if w > h:
        cy = (miny + maxy) / 2
        miny, maxy = cy - w / 2, cy + w / 2
    else:
        cx = (minx + maxx) / 2
        minx, maxx = cx - h / 2, cx + h / 2
    return minx, miny, maxx, maxy


def render_parcel_map(
    context: gpd.GeoDataFrame,
    highlights: list[SubjectHighlight],
    *,
    title: str = "Parcel Map",
    view_buffer_ft: float = 220.0,
    streets: Optional[gpd.GeoDataFrame] = None,
    retired: Optional[gpd.GeoDataFrame] = None,
) -> Figure:
    """Reference look: white fills, black outlines, colored highlights, callouts."""
    ctx = context.to_crs(config.PROJECTED_CRS)
    fig, ax = _setup_figure(title)

    ctx.plot(ax=ax, facecolor=config.PARCEL_FILL, edgecolor=config.PARCEL_EDGE,
             linewidth=config.PARCEL_LW)

    for h in highlights:
        proj = h.parcel.to_crs(config.PROJECTED_CRS)
        proj.plot(ax=ax, facecolor=h.color, edgecolor="black",
                  linewidth=config.PARCEL_LW * 1.5, alpha=h.alpha)

    minx, miny, maxx, maxy = _view_window(highlights, view_buffer_ft) if highlights else ctx.total_bounds
    ax.set_xlim(minx, maxx)
    ax.set_ylim(miny, maxy)
    ax.set_aspect("equal", adjustable="box")

    _label_parcels(ax, ctx, (minx, miny, maxx, maxy), retired=retired)
    _label_blocks(ax, ctx, (minx, miny, maxx, maxy))
    if streets is not None and not streets.empty:
        _label_streets_along_centerlines(
            ax, streets.to_crs(config.PROJECTED_CRS), (minx, miny, maxx, maxy)
        )
    _draw_compass(fig, (minx, miny, maxx, maxy))

    used: set = set()
    for h in highlights:
        proj = h.parcel.to_crs(config.PROJECTED_CRS)
        callout(ax, proj.geometry.iloc[0], h.label, used_slots=used)

    return fig


def _short_lot(blklot: str | None, lot_num: str | None) -> str:
    """Return the 3-4 char lot suffix typically shown on assessor maps.

    blklot is block_num + lot_num concatenated (e.g., '0611018' = block 0611
    lot 018). Prefer lot_num if present and non-empty.
    """
    if lot_num and str(lot_num).strip():
        return str(lot_num).strip().lstrip("0") or "0"
    if not blklot:
        return ""
    # Fall back: drop the 4-digit block prefix.
    s = str(blklot)
    return s[4:].lstrip("0") or s[4:] or s


def _safe_polylabel(geom, tolerance: float = 2.0):
    """Pole-of-inaccessibility (most-central interior point) for a (multi)polygon.

    Returns None on failure. polylabel needs a single Polygon; for MultiPolygon
    we pick the largest member first.
    """
    from shapely.ops import polylabel
    from shapely.geometry import MultiPolygon
    try:
        if isinstance(geom, MultiPolygon):
            geom = max(geom.geoms, key=lambda g: g.area)
        if geom is None or geom.is_empty:
            return None
        return polylabel(geom, tolerance=tolerance)
    except Exception:
        return None


def _true_north_angle_deg(view: tuple[float, float, float, float]) -> float:
    """Angle (degrees CCW from +x axis) of true north as drawn on the map.

    In a Lambert Conformal Conic like EPSG:2227, grid north drifts from true
    north by the meridian-convergence angle, which depends on longitude.
    We compute this empirically by stepping +1 m in latitude from the view
    centroid and seeing where it lands in projected coords.
    """
    minx, miny, maxx, maxy = view
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    proj_to_geo = Transformer.from_crs(config.PROJECTED_CRS, config.SOURCE_CRS, always_xy=True)
    geo_to_proj = Transformer.from_crs(config.SOURCE_CRS, config.PROJECTED_CRS, always_xy=True)
    lon, lat = proj_to_geo.transform(cx, cy)
    # 1/3600 of a degree of latitude ~ 30 m on the ground; plenty for an angle.
    dx, dy = geo_to_proj.transform(lon, lat + 1 / 3600.0)
    return math.degrees(math.atan2(dy - cy, dx - cx))


def _draw_compass(fig: Figure, view: tuple[float, float, float, float]) -> None:
    """Compass rose in the upper-left of the figure, rotated to true north.

    True-north direction is computed from the projection's meridian convergence
    at the view centroid, so in EPSG:2227 (Lambert CC) the N arrow will tilt
    slightly off "grid up" — by ~1° in San Francisco. Geographically correct.
    """
    ang_rad = math.radians(_true_north_angle_deg(view))
    ax = fig.add_axes((0.05, 0.82, 0.10, 0.10))
    ax.set_xlim(-1.4, 1.4)
    ax.set_ylim(-1.4, 1.4)
    ax.set_aspect("equal")
    ax.set_axis_off()

    cN, sN = math.cos(ang_rad), math.sin(ang_rad)
    # True north unit vector in axes coords:
    nx, ny = cN, sN
    # East = N rotated -90° (right-handed map, E to the right of N).
    ex, ey = sN, -cN

    ax.plot([-nx, nx], [-ny, ny], color="black", lw=1.2)
    ax.plot([-ex, ex], [-ey, ey], color="black", lw=0.8)
    ax.annotate("", xy=(nx, ny), xytext=(nx * 0.5, ny * 0.5),
                arrowprops=dict(arrowstyle="-|>", color="black", lw=1.4))
    lbl_kw = dict(ha="center", va="center", fontsize=8, fontweight="bold",
                  family="sans-serif")
    ax.text(nx * 1.30, ny * 1.30, "N", **lbl_kw)
    ax.text(-nx * 1.30, -ny * 1.30, "S", **lbl_kw)
    ax.text(ex * 1.30, ey * 1.30, "E", **lbl_kw)
    ax.text(-ex * 1.30, -ey * 1.30, "W", **lbl_kw)


def _sort_lots(lots: list[str]) -> list[str]:
    """Sort lot strings numerically when possible (e.g. '009' < '045' < '12A')."""
    import re
    def key(s: str) -> tuple[int, str]:
        m = re.match(r"^(\d+)", s)
        return (int(m.group(1)) if m else 10**9, s)
    seen: set[str] = set()
    uniq = [l for l in lots if l and not (l in seen or seen.add(l))]
    return sorted(uniq, key=key)


def _combine_lot_labels(lots: list[str]) -> str:
    """Combine a stack of lot strings into a single label, SF assessor style.

    1 lot:  "16"
    2 lots: "48&49"        (& separator)
    3+:     "45/47"        (min/max range)
    """
    uniq = _sort_lots(lots)
    if not uniq:
        return ""
    if len(uniq) == 1:
        return uniq[0]
    if len(uniq) == 2:
        return f"{uniq[0]}&{uniq[-1]}"
    return f"{uniq[0]}/{uniq[-1]}"


def _year_from_date(s: str | None) -> str | None:
    """Two-digit year from a Socrata calendar-date string (e.g. '2007-07-20T...')."""
    if not s or len(s) < 4:
        return None
    try:
        return s[2:4]
    except Exception:
        return None


def _find_parent_row(grp: gpd.GeoDataFrame) -> int | None:
    """Return positional index of a row that is a real "parent still active":
    its geometry contains the representative points of every other row AND
    its date_rec_add is older (or null) than every other row's. Returns None
    when the group is just siblings from a single subdivision.

    Tie-breaker (multiple valid containers): the largest area.
    """
    geoms = grp.geometry.tolist()
    n = len(geoms)
    if n < 2:
        return None
    rps = [g.representative_point() if g is not None and not g.is_empty else None
           for g in geoms]
    dates: list[str | None] = []
    if "date_rec_add" in grp.columns:
        for d in grp["date_rec_add"].tolist():
            dates.append(d if isinstance(d, str) and d else None)
    else:
        dates = [None] * n

    candidates: list[tuple[float, int]] = []
    for i, gi in enumerate(geoms):
        if gi is None or gi.is_empty:
            continue
        # Geometric containment of all others.
        contains_all = True
        for j, rp in enumerate(rps):
            if j == i or rp is None:
                continue
            if not gi.contains(rp):
                contains_all = False
                break
        if not contains_all:
            continue
        # Age check: parent's date_rec_add must be older than (or null while
        # others have a real value). If everyone shares the same date, this
        # is a sibling subdivision, not a parent-still-active situation.
        di = dates[i]
        others = [dates[j] for j in range(n) if j != i]
        others_real = [d for d in others if d]
        if di is None and others_real:
            pass  # parent has no date, children have dates -> looks like parent
        elif di is not None and others_real and all(di < d for d in others_real):
            pass  # parent strictly older than every child
        else:
            continue  # not a parent
        candidates.append((gi.area, i))
    if not candidates:
        return None
    candidates.sort(reverse=True)
    return candidates[0][1]


def _overlap_groups(geoms: list, overlap_ratio: float = 0.7) -> list[int]:
    """Assign each geom an integer group id; geoms whose intersection covers
    more than `overlap_ratio` of the smaller one are placed in the same group.

    Uses STRtree to keep the all-pairs check fast on big bboxes.
    """
    from shapely.strtree import STRtree

    n = len(geoms)
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    valid_idx = [i for i, g in enumerate(geoms)
                 if g is not None and not g.is_empty]
    tree = STRtree([geoms[i] for i in valid_idx])

    for i in valid_idx:
        gi = geoms[i]
        # STRtree returns indices into the input list (valid_idx-relative).
        candidates = tree.query(gi)
        for c in candidates:
            j = valid_idx[int(c)]
            if j <= i:
                continue
            gj = geoms[j]
            try:
                inter = gi.intersection(gj).area
            except Exception:
                continue
            denom = min(gi.area, gj.area)
            if denom > 0 and inter / denom >= overlap_ratio:
                union(i, j)

    return [find(i) for i in range(n)]


def _build_retired_index(retired: gpd.GeoDataFrame | None) -> dict[tuple[str, str], str]:
    """Map (block_num, date_rec_drop[:10]) -> retired lot_num.

    Lets us look up the pre-split lot for a condo group by matching the group's
    earliest date_rec_add against retired parcels' date_rec_drop on the same block.
    """
    if retired is None or retired.empty:
        return {}
    needed = {"block_num", "date_rec_drop", "lot_num"}
    if not needed.issubset(retired.columns):
        return {}
    idx: dict[tuple[str, str], str] = {}
    for _, r in retired.iterrows():
        block = r.get("block_num")
        drop = r.get("date_rec_drop")
        lot = r.get("lot_num")
        if not block or not drop or not lot:
            continue
        idx[(str(block), str(drop)[:10])] = str(lot).lstrip("0") or str(lot)
    return idx


def _label_parcels(ax: plt.Axes, parcels: gpd.GeoDataFrame,
                   view: tuple[float, float, float, float],
                   retired: Optional[gpd.GeoDataFrame] = None) -> None:
    """Lot-number label per parcel footprint.

    Condo lots sharing a `mapblklot` are collapsed into a single combined label
    following SF assessor convention:
      - 1 lot:  "16"
      - 2 lots: "48&49"
      - 3+:     "45/47"

    Where date data is available, a small second line shows the year of split
    and the original (pre-split) lot when discoverable from retired parcels:
      "'07 was 8"
    """
    if not {"blklot", "lot_num"}.intersection(parcels.columns):
        return
    vminx, vminy, vmaxx, vmaxy = view
    view_diag = ((vmaxx - vminx) ** 2 + (vmaxy - vminy) ** 2) ** 0.5
    min_dim = view_diag * 0.003

    retired_idx = _build_retired_index(retired)

    # Group overlapping parcels via union-find. Two parcels are "linked" if
    # their intersection covers >70% of the smaller one's area; this catches
    # both stacked condos (full overlap) and the common DataSF artifact where
    # a subdivided parent parcel stays active alongside its children.
    parcels = parcels.copy().reset_index(drop=True)
    parcels["_stack"] = _overlap_groups(parcels.geometry.tolist())
    groups = parcels.groupby("_stack")

    for _key, grp in groups:
        # Place label on the union footprint (handles parent + children).
        try:
            geom = grp.geometry.union_all()
        except Exception:
            geom = grp.geometry.iloc[0]
        if geom is None or geom.is_empty:
            continue
        gminx, gminy, gmaxx, gmaxy = geom.bounds
        if gmaxx < vminx or gminx > vmaxx or gmaxy < vminy or gminy > vmaxy:
            continue
        if (gmaxx - gminx) < min_dim or (gmaxy - gminy) < min_dim:
            continue

        # Detect a "parent still active" within the group: a member whose
        # geometry contains the representative point of every other member.
        # When found, we exclude its lot from the combined label and use it
        # as the "was X" original. This matches SF PIM behavior — e.g. on
        # block 0826, lot 016 "became 029 and 030 on 1996-10-25", but DataSF
        # leaves 016 marked active so a naive group includes all three.
        rows = list(grp.itertuples(index=False))
        parent_idx = _find_parent_row(grp)
        if parent_idx is not None and len(rows) >= 2:
            child_rows = grp.drop(grp.index[parent_idx])
            parent_row = grp.iloc[parent_idx]
        else:
            child_rows = grp
            parent_row = None

        lots = [_short_lot(r["blklot"], r.get("lot_num"))
                for _, r in child_rows.iterrows()]
        primary = _combine_lot_labels(lots)
        if not primary:
            continue

        # Year + original lot.
        sub_line: str | None = None
        if "date_rec_add" in child_rows.columns:
            add_dates = [d for d in child_rows["date_rec_add"].tolist()
                         if isinstance(d, str) and d]
            yr = _year_from_date(min(add_dates)) if add_dates else None
            orig: str | None = None
            if parent_row is not None:
                orig = _short_lot(parent_row.get("blklot"), parent_row.get("lot_num"))
            elif add_dates and "block_num" in child_rows.columns:
                block = child_rows["block_num"].iloc[0]
                orig = retired_idx.get((str(block), min(add_dates)[:10]))
            if yr and orig:
                sub_line = f"'{yr} was {orig}"
            elif yr and len(lots) > 1:
                sub_line = f"'{yr}"
            elif orig:
                sub_line = f"was {orig}"

        pt = geom.representative_point()
        fs_primary = 5.5 if len(primary) <= 6 else 4.5
        if sub_line:
            # Two-line label centered on the parcel.
            ax.text(pt.x, pt.y, primary, fontsize=fs_primary, color="#222",
                    ha="center", va="bottom", family="sans-serif")
            ax.text(pt.x, pt.y, sub_line, fontsize=3.8, color="#555",
                    ha="center", va="top", family="sans-serif", style="italic")
        else:
            ax.text(pt.x, pt.y, primary, fontsize=fs_primary, color="#222",
                    ha="center", va="center", family="sans-serif")


def _label_blocks(ax: plt.Axes, parcels: gpd.GeoDataFrame,
                  view: tuple[float, float, float, float],
                  *, avoid_points: list[tuple[float, float]] | None = None,
                  ) -> None:
    """Dark block number centered on each block visible in the view.

    Style matches the city's zoning map: sharp dark text with a thin white
    halo so it stays legible over any zoning color underneath. When
    `avoid_points` is given (e.g. zoning-label anchors) we try several
    interior positions and pick the one farthest from those anchors.
    """
    if "block_num" not in parcels.columns:
        return
    vminx, vminy, vmaxx, vmaxy = view
    view_diag = ((vmaxx - vminx) ** 2 + (vmaxy - vminy) ** 2) ** 0.5
    avoid_r = view_diag * 0.04
    from shapely.geometry import box as _box
    view_poly = _box(vminx, vminy, vmaxx, vmaxy)
    halo = [path_effects.withStroke(linewidth=2.5, foreground="white")]
    for block_num, grp in parcels.groupby("block_num"):
        if not block_num:
            continue
        in_view = grp[grp.intersects(view_poly)]
        if in_view.empty:
            continue
        try:
            u = in_view.geometry.union_all()
        except Exception:
            u = in_view.geometry.iloc[0]
        c = _pick_label_point(u, avoid_points or [], avoid_r)
        if c is None:
            c = u.representative_point()
        if not (vminx <= c.x <= vmaxx and vminy <= c.y <= vmaxy):
            continue
        ax.text(c.x, c.y, str(block_num), fontsize=10, fontweight="normal",
                color="#222", ha="center", va="center",
                family="sans-serif", zorder=4, path_effects=halo)


def _label_zoning_districts(
    ax: plt.Axes, zproj: gpd.GeoDataFrame, code_col: str,
    view: tuple[float, float, float, float],
    *, registered_points: list[tuple[float, float]] | None = None,
) -> None:
    """One bold zoning-code label per connected district in the view.

    Dissolves adjacent same-code polygons, then for each connected component
    places a label at its pole-of-inaccessibility (shapely.polylabel) so the
    text sits well inside the district. When a label would land too close to
    a block-number anchor, we try a few backup interior points before falling
    back to the original spot.
    """
    if code_col not in zproj.columns:
        return
    vminx, vminy, vmaxx, vmaxy = view
    view_diag = ((vmaxx - vminx) ** 2 + (vmaxy - vminy) ** 2) ** 0.5
    min_area = (view_diag * 0.04) ** 2  # skip slivers smaller than ~4% of view

    halo = [path_effects.withStroke(linewidth=3.0, foreground="white")]
    dissolved = zproj.dissolve(by=code_col)

    from shapely.geometry import MultiPolygon
    for code, row in dissolved.iterrows():
        geom = row.geometry
        if geom is None or geom.is_empty:
            continue
        parts = list(geom.geoms) if isinstance(geom, MultiPolygon) else [geom]
        for part in parts:
            if part.is_empty or part.area < min_area:
                continue
            anchor = _safe_polylabel(part) or part.representative_point()
            ax.text(anchor.x, anchor.y, str(code),
                    fontsize=12, fontweight="bold", color="black",
                    ha="center", va="center", family="sans-serif",
                    zorder=5, path_effects=halo)
            if registered_points is not None:
                registered_points.append((anchor.x, anchor.y))


def _pick_label_point(geom, avoid: list[tuple[float, float]], avoid_r: float):
    """Choose an interior point of `geom` that's >= avoid_r away from every
    point in `avoid`, falling back to polylabel if no good alternative exists.
    """
    primary = _safe_polylabel(geom)
    if primary is None:
        return geom.representative_point()
    if not avoid or _min_dist(primary, avoid) >= avoid_r:
        return primary

    # Try a couple of backups: split the geometry roughly in halves and try
    # polylabel on each side, picking whichever maximizes distance to avoid.
    best = primary
    best_d = _min_dist(primary, avoid)
    minx, miny, maxx, maxy = geom.bounds
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    from shapely.geometry import box as _box
    halves = [
        _box(minx, miny, cx, maxy),    # left
        _box(cx, miny, maxx, maxy),    # right
        _box(minx, miny, maxx, cy),    # bottom
        _box(minx, cy, maxx, maxy),    # top
    ]
    for h in halves:
        try:
            sub = geom.intersection(h)
        except Exception:
            continue
        if sub.is_empty or sub.area < geom.area * 0.1:
            continue
        pt = _safe_polylabel(sub)
        if pt is None:
            continue
        d = _min_dist(pt, avoid)
        if d > best_d:
            best, best_d = pt, d
    return best


def _min_dist(pt, others: list[tuple[float, float]]) -> float:
    return min(((pt.x - x) ** 2 + (pt.y - y) ** 2) ** 0.5 for x, y in others)


# Generic zoning -> color palette. Stable across runs (sorted by zoning code).
_ZONING_CMAP = "tab20"


def render_zoning_map(
    parcels_ctx: gpd.GeoDataFrame,
    zoning: gpd.GeoDataFrame,
    highlights: list[SubjectHighlight],
    *,
    title: str = "Zoning Map",
    view_buffer_ft: float = 220.0,
    streets: Optional[gpd.GeoDataFrame] = None,
) -> Figure:
    """Color zoning polygons by district, label districts, mark subject with circle."""
    zproj = zoning.to_crs(config.PROJECTED_CRS)
    pctx = parcels_ctx.to_crs(config.PROJECTED_CRS)

    # Clip zoning to the highlights' buffered window (not full context bbox).
    if highlights:
        minx, miny, maxx, maxy = _view_window(highlights, view_buffer_ft)
    else:
        minx, miny, maxx, maxy = pctx.total_bounds
    from shapely.geometry import box as _box
    clip_poly = _box(minx, miny, maxx, maxy)
    zproj = zproj[zproj.intersects(clip_poly)].copy()
    zproj["geometry"] = zproj.geometry.intersection(clip_poly)

    fig, ax = _setup_figure(title)

    # Color by zoning_sim (e.g., RH-1, NCT-3); fall back to 'zoning' field.
    color_col = "zoning_sim" if "zoning_sim" in zproj.columns else "zoning"
    zproj.plot(
        ax=ax, column=color_col, categorical=True, cmap=_ZONING_CMAP,
        edgecolor="black", linewidth=0.6, alpha=0.55, legend=True,
        legend_kwds={"loc": "upper left", "bbox_to_anchor": (1.005, 1.0),
                     "ncol": 1, "fontsize": 9, "frameon": False, "title": "Zoning"},
    )
    # Overlay parcel outlines (thin) for spatial reference.
    pctx.boundary.plot(ax=ax, color="black", linewidth=0.25, alpha=0.5)

    # District labels: dissolve adjacent same-code polygons, label each
    # connected component once at its pole-of-inaccessibility. This matches
    # the city's zoning map (one bold label per district area) instead of
    # peppering a label on every polygon.
    ax.set_xlim(minx, maxx)
    ax.set_ylim(miny, maxy)
    ax.set_aspect("equal", adjustable="box")

    # Zoning labels go down FIRST (bold, larger, anchored to district shape).
    # Block labels then dodge around them — block numbers are smaller and
    # easier to slot into gaps.
    zoning_label_pts: list[tuple[float, float]] = []
    _label_zoning_districts(ax, zproj, color_col, (minx, miny, maxx, maxy),
                             registered_points=zoning_label_pts)
    _label_blocks(ax, pctx, (minx, miny, maxx, maxy),
                  avoid_points=zoning_label_pts)
    if streets is not None and not streets.empty:
        _label_streets_along_centerlines(
            ax, streets.to_crs(config.PROJECTED_CRS), (minx, miny, maxx, maxy)
        )
    _draw_compass(fig, (minx, miny, maxx, maxy))

    # Subject marker: open circle, not a fill.
    used: set = set()
    for h in highlights:
        proj = h.parcel.to_crs(config.PROJECTED_CRS)
        geom = proj.geometry.iloc[0]
        cx, cy = geom.centroid.x, geom.centroid.y
        # Tight circle that contains the parcel with ~25% padding.
        gminx, gminy, gmaxx, gmaxy = geom.bounds
        r = max(gmaxx - gminx, gmaxy - gminy) * 0.6
        ax.add_patch(Circle((cx, cy), r, fill=False, edgecolor=h.color,
                            linewidth=2.5, zorder=5))
        callout(ax, geom, h.label, used_slots=used)

    return fig


def render_sanborn_page(
    pdf_bytes: bytes,
    *,
    mapfile: str,
    block_num: str,
    subject_label: str = "SUBJECT PROPERTY",
    dpi: int = 250,
) -> Figure:
    """Render the Sanborn sheet as a full 8.5x11 page in the output PDF.

    No on-image highlight: each sheet covers multiple blocks at varying
    rotations and crops, so projecting the subject parcel onto the raster
    would require per-sheet calibration we don't have. The caption tells the
    reader which block to look for.
    """
    import fitz
    import numpy as np

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    page = doc[0]
    pix = page.get_pixmap(dpi=dpi)
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    if pix.n == 4:
        img = img[:, :, :3]
    doc.close()

    fig, ax = _setup_figure("Sanborn Map")
    ax.imshow(img)
    ax.set_aspect("equal")
    ax.set_axis_off()

    block_label = str(block_num).lstrip("0") or str(block_num)
    fig.text(
        0.5, 0.08,
        f"{subject_label} — Block {block_label} (Sanborn sheet {mapfile})",
        ha="center", va="center",
        fontsize=11, color="white", fontweight="bold", family="sans-serif",
        bbox=dict(boxstyle="square,pad=0.5", fc="black", ec="black"),
    )
    return fig


_ORDINAL_SUFFIX_RE = re.compile(r"(\d+)(St|Nd|Rd|Th)\b")


def _format_street_name(name: str) -> str:
    """Title-case a street name, rendering ordinal suffixes as superscripts.

    `str.title()` produces "18Th Street" / "23Rd Avenue" from upstream
    uppercase names; the mixed-case suffix reads as a typo. Rewrite the
    ``\\d+(st|nd|rd|th)`` portion as matplotlib mathtext so it renders as a
    proper superscript ("18ᵗʰ Street").
    """
    titled = str(name).title()
    return _ORDINAL_SUFFIX_RE.sub(
        lambda m: f"{m.group(1)}$^{{\\mathrm{{{m.group(2).lower()}}}}}$",
        titled,
    )


def _label_streets_along_centerlines(
    ax: plt.Axes, streets_proj: gpd.GeoDataFrame,
    view: tuple[float, float, float, float],
) -> None:
    """Place each street name along its centerline inside the view.

    One label per street; chosen segment is the one whose midpoint is closest
    to the view center (so labels sit mid-block, not at intersections).
    Label is rotated to match the segment direction.
    """
    import math
    from shapely.geometry import box as _box, LineString, MultiLineString

    if "street" not in streets_proj.columns:
        return

    vminx, vminy, vmaxx, vmaxy = view
    view_poly = _box(vminx, vminy, vmaxx, vmaxy)
    cx, cy = (vminx + vmaxx) / 2, (vminy + vmaxy) / 2

    in_view = streets_proj[streets_proj.intersects(view_poly)].copy()
    if in_view.empty:
        return

    # Clip to the view so the chosen midpoint is actually inside the frame.
    in_view["geometry"] = in_view.geometry.intersection(view_poly)
    in_view = in_view[~in_view.geometry.is_empty]

    for name, grp in in_view.groupby("street"):
        if not name:
            continue
        best_line: LineString | None = None
        best_d = float("inf")
        for geom in grp.geometry:
            for line in (geom.geoms if isinstance(geom, MultiLineString) else [geom]):
                if line.is_empty or not isinstance(line, LineString) or line.length < 1:
                    continue
                mp = line.interpolate(0.5, normalized=True)
                d = (mp.x - cx) ** 2 + (mp.y - cy) ** 2
                if d < best_d:
                    best_d = d
                    best_line = line
        if best_line is None:
            continue

        mp = best_line.interpolate(0.5, normalized=True)
        # Rotation: tangent from a small offset around the midpoint.
        eps = max(best_line.length * 0.05, 5.0)
        a = best_line.interpolate(max(0.5 - eps / best_line.length, 0.0), normalized=True)
        b = best_line.interpolate(min(0.5 + eps / best_line.length, 1.0), normalized=True)
        ang = math.degrees(math.atan2(b.y - a.y, b.x - a.x))
        if ang > 90:
            ang -= 180
        elif ang < -90:
            ang += 180

        ax.text(mp.x, mp.y, _format_street_name(name),
                fontsize=8, color="#222", style="italic",
                ha="center", va="center", rotation=ang, rotation_mode="anchor",
                bbox=dict(boxstyle="round,pad=0.1", fc="white", ec="none", alpha=0.75),
                zorder=4)
