"""Orchestrate: geocode -> fetch context -> render figures -> multi-page PDF."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

import geopandas as gpd
from matplotlib.backends.backend_pdf import PdfPages

from . import config, fetch, geocode, render


def _context_bounds_4326(subject_parcel_4326: gpd.GeoDataFrame, buffer_ft: float) -> tuple[float, float, float, float]:
    """Buffer the subject parcel in feet, return WGS84 bbox for fetch."""
    proj = subject_parcel_4326.to_crs(config.PROJECTED_CRS)
    minx, miny, maxx, maxy = proj.total_bounds
    minx -= buffer_ft
    miny -= buffer_ft
    maxx += buffer_ft
    maxy += buffer_ft
    from shapely.geometry import box
    bbox_gdf = gpd.GeoDataFrame(
        geometry=[box(minx, miny, maxx, maxy)], crs=config.PROJECTED_CRS
    ).to_crs(config.SOURCE_CRS)
    return tuple(bbox_gdf.total_bounds)  # type: ignore[return-value]


def build_pdf(
    address: Optional[str],
    blklot: Optional[str],
    dr_address: Optional[str],
    output: Path,
    *,
    buffer_ft: float = config.CONTEXT_BUFFER_FT,
    include_sanborn: bool = True,
) -> dict:
    """Generate the multi-page demonstrative PDF. Returns a small report dict."""
    if blklot:
        subject = geocode.from_blklot(blklot)
    elif address:
        subject = geocode.geocode(address)
    else:
        raise ValueError("Must provide --address or --blklot")

    highlights = [
        render.SubjectHighlight(parcel=subject.parcel, label="SUBJECT PROPERTY",
                                 color=config.SUBJECT_FILL, alpha=config.SUBJECT_ALPHA)
    ]
    dr_subject = None
    if dr_address:
        dr_subject = geocode.geocode(dr_address)
        highlights.append(
            render.SubjectHighlight(parcel=dr_subject.parcel, label="DR REQUESTOR",
                                     color=config.DR_FILL, alpha=config.DR_ALPHA)
        )

    # Combined bbox covers all highlighted parcels plus the buffer.
    combined = gpd.GeoDataFrame(
        pd_concat([h.parcel for h in highlights]), crs=config.SOURCE_CRS
    )
    bbox = _context_bounds_4326(combined, buffer_ft)

    all_parcels = fetch.fetch_parcels_in_bbox(bbox, include_retired=True)
    if "active" in all_parcels.columns:
        parcels = all_parcels[all_parcels["active"] == True].copy()
        retired = all_parcels[all_parcels["active"] == False].copy()
    else:
        parcels, retired = all_parcels, all_parcels.iloc[0:0]
    zoning = fetch.fetch_zoning_in_bbox(bbox)
    streets = fetch.fetch_streets_in_bbox(bbox)

    output.parent.mkdir(parents=True, exist_ok=True)
    with PdfPages(output) as pdf:
        fig1 = render.render_parcel_map(parcels, highlights, streets=streets,
                                         retired=retired)
        pdf.savefig(fig1, dpi=200)
        fig1.clf()

        fig2 = render.render_zoning_map(parcels, zoning, highlights, streets=streets)
        pdf.savefig(fig2, dpi=200)
        fig2.clf()

        sanborn_info: Optional[dict] = None
        if include_sanborn:
            sanborn_info = _append_sanborn_pages(pdf, highlights)

    return {
        "subject_blklot": subject.blklot,
        "subject_address": subject.address,
        "subject_snapped": subject.snapped,
        "dr_blklot": dr_subject.blklot if dr_subject else None,
        "dr_address": dr_subject.address if dr_subject else None,
        "parcels_in_context": len(parcels),
        "zoning_polys": len(zoning),
        "streets_in_view": len(streets),
        "sanborn": sanborn_info,
        "output": str(output),
    }


def _append_sanborn_pages(pdf: PdfPages, highlights: list) -> Optional[dict]:
    """Append one Sanborn page per distinct subject block. Returns a small report
    describing what was added (or None when nothing matched)."""
    seen: dict[str, str] = {}  # block -> label
    ordered: list[tuple[str, str]] = []
    for h in highlights:
        row = h.parcel.iloc[0]
        block = str(row.get("block_num") or str(row.get("blklot", ""))[:4]).zfill(4)
        if not block or block in seen:
            continue
        seen[block] = h.label
        ordered.append((block, h.label))

    added: list[dict] = []
    for block, label in ordered:
        try:
            info = fetch.fetch_sanborn_for_block(block)
        except Exception as exc:
            added.append({"block": block, "status": f"fetch_error: {exc}"})
            continue
        if not info:
            added.append({"block": block, "status": "no_coverage"})
            continue
        fig = render.render_sanborn_page(
            info["pdf_bytes"],
            mapfile=info["mapfile"],
            block_num=block,
            subject_label=label,
        )
        pdf.savefig(fig, dpi=200)
        fig.clf()
        added.append({"block": block, "mapfile": info["mapfile"], "status": "ok"})
    return {"pages": added} if added else None


def pd_concat(gdfs):
    import pandas as pd
    return pd.concat(gdfs, ignore_index=True)
