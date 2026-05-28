# sf-demonstrator

Generate the standard "demonstrative" exhibits for SF Planning Discretionary
Review packets — a Parcel Map and a Zoning Map with the subject property
highlighted and a callout box + arrow — as a print-ready multi-page PDF.

Pulls parcel and zoning polygons from DataSF (Socrata):
- Parcels: `acdm-wktn`
- Zoning:  `3i4a-hu95`

## Quick start

```bash
uv sync
uv run sf-demonstrator --address "2302 Steiner St" --output exhibits.pdf
```

Optional second highlight (DR requestor parcel, drawn in green):

```bash
uv run sf-demonstrator \
  --address "2302 Steiner St" \
  --dr-address "2358 Steiner St" \
  --output exhibits.pdf
```

Bypass geocoding when you already know the parcel:

```bash
uv run sf-demonstrator --blklot 0611018 --output exhibits.pdf
```

## Notes

- Geocoding is address-range based (uses DataSF `from_address_num`/`to_address_num`
  and same-parity matching). Misses snap to the nearest parcel on the same street;
  the CLI tells you when this happens.
- The reference fixture in the spec ("2301 Steiner St") does not exist as a
  parcel in the city data. Use **2302 Steiner St** (blklot `0611018`).
- All plotting is reprojected to EPSG:2227 (CA State Plane III, US ft) so
  aspect ratio is true to scale.
- Sanborn (M5) is not implemented.

## Tests

```bash
uv run pytest -q
```

Tests hit the live DataSF API to catch endpoint regressions.
