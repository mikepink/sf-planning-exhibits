"""Fetch parcel + zoning data from DataSF (Socrata)."""
from __future__ import annotations

import io
import json
import re
from typing import Optional

import geopandas as gpd
import requests
from shapely.geometry import Polygon, box

from . import config

_USER_AGENT = "sf-demonstrator/0.1 (hackathon)"


def _socrata_geojson(resource: str, where: str, *, select: Optional[str] = None) -> gpd.GeoDataFrame:
    """Hit the Socrata GeoJSON endpoint and return a GeoDataFrame (EPSG:4326)."""
    params = {"$where": where, "$limit": config.SOCRATA_LIMIT}
    if select:
        params["$select"] = select
    url = f"{config.DATASF_BASE}/{resource}.geojson"
    r = requests.get(url, params=params, headers={"User-Agent": _USER_AGENT}, timeout=30)
    r.raise_for_status()
    fc = r.json()
    if not fc.get("features"):
        return gpd.GeoDataFrame(geometry=[], crs=config.SOURCE_CRS)
    gdf = gpd.GeoDataFrame.from_features(fc["features"], crs=config.SOURCE_CRS)
    return gdf


def fetch_parcel_by_blklot(blklot: str) -> gpd.GeoDataFrame:
    """Return one parcel row (or empty) for an exact blklot match."""
    safe = blklot.replace("'", "''")
    return _socrata_geojson(config.PARCELS_RESOURCE, f"blklot='{safe}'")


def _normalize_street(name: str) -> str:
    name = name.strip().upper()
    # Strip trailing street-type word; DataSF stores name/type in separate cols.
    name = re.sub(r"\s+(ST|STREET|AVE|AVENUE|BLVD|BOULEVARD|DR|DRIVE|RD|ROAD|LN|LANE|CT|COURT|PL|PLACE|WAY|TER|TERRACE)\.?$",
                  "", name)
    return name.strip()


def search_parcels_by_address(num: int, street: str) -> gpd.GeoDataFrame:
    """Find parcels matching an address. Tries exact then nearest on same street."""
    street_norm = _normalize_street(street).replace("'", "''")
    # Try exact (from <= num <= to). Address cols are TEXT in source, so build
    # a numeric guard via length+lex compare. Easier: pull every parcel on the
    # street and filter in Python.
    where = f"upper(street_name)='{street_norm}' AND active=true"
    gdf = _socrata_geojson(config.PARCELS_RESOURCE, where)
    if gdf.empty:
        return gdf

    def _to_int(x):
        try:
            return int(x)
        except (TypeError, ValueError):
            return None

    gdf["_from"] = gdf["from_address_num"].map(_to_int)
    gdf["_to"] = gdf["to_address_num"].map(_to_int)
    gdf = gdf.dropna(subset=["_from", "_to"]).copy()

    # Same-parity filter (odd/even side of street).
    same_parity = gdf[(gdf["_from"] % 2) == (num % 2)]
    if not same_parity.empty:
        gdf = same_parity

    in_range = gdf[(gdf["_from"] <= num) & (gdf["_to"] >= num)]
    if not in_range.empty:
        return in_range.drop(columns=["_from", "_to"])

    # Snap to nearest by midpoint of the parcel's address range.
    gdf["_mid"] = (gdf["_from"] + gdf["_to"]) / 2
    gdf["_dist"] = (gdf["_mid"] - num).abs()
    nearest = gdf.sort_values("_dist").head(1)
    return nearest.drop(columns=["_from", "_to", "_mid", "_dist"])


def fetch_parcels_in_bbox(bounds_4326: tuple[float, float, float, float],
                          *, include_retired: bool = False) -> gpd.GeoDataFrame:
    """Parcels intersecting a WGS84 (minx,miny,maxx,maxy) envelope.

    By default only active parcels are returned. Set include_retired=True to
    also include dropped parcels (useful for joining condo lots back to their
    pre-split originals).
    """
    minx, miny, maxx, maxy = bounds_4326
    poly_wkt = (
        f"POLYGON(({minx} {miny}, {maxx} {miny}, {maxx} {maxy}, "
        f"{minx} {maxy}, {minx} {miny}))"
    )
    if include_retired:
        where = f"intersects(shape, '{poly_wkt}')"
    else:
        where = f"active=true AND intersects(shape, '{poly_wkt}')"
    return _socrata_geojson(config.PARCELS_RESOURCE, where)


def fetch_zoning_in_bbox(bounds_4326: tuple[float, float, float, float]) -> gpd.GeoDataFrame:
    """Zoning polygons intersecting a WGS84 envelope."""
    minx, miny, maxx, maxy = bounds_4326
    poly_wkt = (
        f"POLYGON(({minx} {miny}, {maxx} {miny}, {maxx} {maxy}, "
        f"{minx} {maxy}, {minx} {miny}))"
    )
    where = f"intersects(the_geom, '{poly_wkt}')"
    return _socrata_geojson(config.ZONING_RESOURCE, where)


def fetch_sanborn_for_block(block_num: str) -> Optional[dict]:
    """Look up the Sanborn (1990s) sheet covering an SF assessor block.

    Hits the SF Planning ArcGIS Sanborn coverage layer through the public
    proxy used by PIM, then downloads the sheet PDF. Returns a dict with
    `mapfile`, `pdf_url`, and `pdf_bytes`, or None if the block has no
    Sanborn coverage (a handful of blocks — e.g. piers, large parks — don't).
    """
    block = str(block_num).zfill(4)
    query_url = (
        f"{config.SANBORN_LAYER_URL}/query"
        f"?where=BLOCK_NUM%3D%27{block}%27"
        f"&outFields=BLOCK_NUM,MAPFILE,PDFs_1990&returnGeometry=false&f=json"
    )
    proxy_url = f"{config.SFPLANNING_PROXY}?{query_url}"
    r = requests.get(
        proxy_url,
        headers={"User-Agent": _USER_AGENT, "Referer": "https://sfplanninggis.org/pim/"},
        timeout=30,
    )
    r.raise_for_status()
    payload = r.json()
    features = payload.get("features") or []
    if not features:
        return None
    attrs = features[0].get("attributes") or {}
    mapfile = attrs.get("MAPFILE")
    if not mapfile:
        return None
    pdf_url = attrs.get("PDFs_1990") or f"{config.SANBORN_PDF_BASE}/{mapfile}"
    pdf_resp = requests.get(pdf_url, headers={"User-Agent": _USER_AGENT}, timeout=60)
    pdf_resp.raise_for_status()
    return {"mapfile": mapfile, "pdf_url": pdf_url, "pdf_bytes": pdf_resp.content}


def fetch_streets_in_bbox(bounds_4326: tuple[float, float, float, float]) -> gpd.GeoDataFrame:
    """Active street centerlines intersecting a WGS84 envelope."""
    minx, miny, maxx, maxy = bounds_4326
    poly_wkt = (
        f"POLYGON(({minx} {miny}, {maxx} {miny}, {maxx} {maxy}, "
        f"{minx} {maxy}, {minx} {miny}))"
    )
    where = f"active=true AND intersects(line, '{poly_wkt}')"
    return _socrata_geojson(config.STREETS_RESOURCE, where)
