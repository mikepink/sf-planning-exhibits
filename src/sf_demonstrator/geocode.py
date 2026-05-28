"""Address -> subject parcel."""
from __future__ import annotations

import re
from dataclasses import dataclass

import geopandas as gpd

from . import fetch


_ADDRESS_RE = re.compile(r"^\s*(\d+)\s+(.+?)\s*$")


@dataclass(frozen=True)
class Subject:
    blklot: str
    address: str          # canonical "NUM STREET TYPE"
    parcel: gpd.GeoDataFrame  # 1-row GDF in EPSG:4326
    snapped: bool         # True if we used a nearest-match fallback


def parse_address(address: str) -> tuple[int, str]:
    m = _ADDRESS_RE.match(address)
    if not m:
        raise ValueError(f"Could not parse address: {address!r} (expected '123 Main St')")
    return int(m.group(1)), m.group(2)


def geocode(address: str) -> Subject:
    num, street = parse_address(address)
    matches = fetch.search_parcels_by_address(num, street)
    if matches.empty:
        raise LookupError(f"No SF parcels on street matching {street!r}")
    row = matches.iloc[0]
    snapped = not (row["from_address_num"] and int(row["from_address_num"]) <= num <= int(row["to_address_num"]))
    canonical = f"{row['from_address_num']} {row['street_name']} {row.get('street_type') or ''}".strip()
    return Subject(
        blklot=row["blklot"],
        address=canonical,
        parcel=matches.iloc[[0]].reset_index(drop=True),
        snapped=snapped,
    )


def from_blklot(blklot: str) -> Subject:
    gdf = fetch.fetch_parcel_by_blklot(blklot)
    if gdf.empty:
        raise LookupError(f"No parcel with blklot={blklot!r}")
    row = gdf.iloc[0]
    canonical = f"{row.get('from_address_num','')} {row.get('street_name','')} {row.get('street_type','')}".strip()
    return Subject(blklot=blklot, address=canonical, parcel=gdf.iloc[[0]].reset_index(drop=True), snapped=False)
