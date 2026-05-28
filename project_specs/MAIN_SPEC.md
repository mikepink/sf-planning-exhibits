# sf-demonstrator — Project Spec

## One-liner
A Python CLI that takes a San Francisco address (or block/lot) and auto-generates the standard set of "demonstrative" exhibits used in SF Planning Discretionary Review (DR) packets — a Parcel Map and a Zoning Map (Sanborn Map as a stretch goal) — each with the subject property highlighted and labeled with a callout box + arrow. Output is a print-ready multi-page PDF (8.5×11 exhibits).

## Why this exists (context for you, Claude Code)
In SF, DR hearing packets contain a boilerplate set of annotated maps. Today a planner or land-use consultant makes these by hand: they open the SF Planning **Property Information Map (PIM)**, screenshot the parcel/zoning/Sanborn views, paste them into PowerPoint, and manually draw a colored highlight on the subject parcel plus a black callout box ("SUBJECT PROPERTY") with an arrow. The look is intentionally plain — Helvetica/Arial in a solid black box, thin black parcel outlines, a single highlighted lot.

This project automates the data-pull + annotation so the whole set is generated from an address in seconds. The reference aesthetic to reproduce:
- **Parcel map:** white fill, thin black parcel boundaries, subject parcel filled (red, ~40% alpha). Optional second parcel filled green for a "DR requestor" property. Black callout box(es) with white text + arrow pointing to each highlighted parcel. Street names labeled on the bounding streets.
- **Zoning map:** parcels (or zoning polygons) shaded by zoning district with district labels (RH-1, RH-2, RM-1, NCD, etc.), and a circle or marker over the subject parcel rather than a fill.

This is a deterministic GIS + plotting pipeline. There is no LLM/agent in the core path. Keep it simple.

## Tech stack (hard constraints)
- Python 3.11+
- `geopandas` + `shapely` for geometry
- `matplotlib` for rendering AND annotation (its `annotate()` does the callout-box + arrow natively — use it, don't reinvent)
- `requests` for data fetching
- `pyproj` (comes with geopandas) for projection
- `matplotlib.backends.backend_pdf.PdfPages` to emit the multi-page PDF
- `click` or `argparse` for the CLI
- No web frontend. No database. No heavy GIS server. Files in, PDF out.

## Data sources
> **Milestone 0 — verify endpoints before writing fetch code.** Do not hardcode dataset IDs from memory. Open the catalogs, confirm the current resource IDs/layer URLs, and write them into a `config.py`. If an endpoint 404s, find the live equivalent.

Two candidate sources, both public:
1. **DataSF (Socrata / SODA API)** at `https://data.sfgov.org` — look for the **parcels** dataset (active/retired parcels, has `blklot`/`mapblklot` + geometry) and the **zoning districts** dataset. SODA returns GeoJSON via `$query` or the `.geojson` export. Good for bulk polygon pulls.
2. **SF ArcGIS REST services** (the PIM backend, e.g. `sfplanninggis.org` / `services.sfgov.org`) — parcel and zoning **FeatureServer** layers support `query?geometry=...&f=geojson` with spatial filters (envelope/intersects). Better for "give me everything within this bbox."

Pick whichever is less painful for spatial bbox queries; ArcGIS `query` with an envelope is usually cleanest. Geocoding address → block/lot can ride on the same parcel dataset (it carries addresses) — no third-party geocoder needed for MVP.

### Rendering notes (get the look right)
- Reproject everything to a **projected CRS** before plotting (EPSG:2227 CA State Plane III, or EPSG:3857) so the aspect ratio isn't distorted. Never plot raw lat/lon.
- Compute a bounding box around the subject parcel (e.g. subject bounds buffered by ~150–250 ft) and fetch all parcels intersecting it for context.
- Parcel map: `gdf.plot(ax=ax, facecolor="white", edgecolor="black", linewidth=0.5)`, then overplot the subject parcel with `facecolor="red", alpha=0.4`.
- Callout: `ax.annotate("SUBJECT PROPERTY", xy=subject.centroid, xytext=(offset), bbox=dict(boxstyle="square", fc="black"), color="white", fontweight="bold", arrowprops=dict(arrowstyle="-|>", color="black", lw=2))`. Place the text box below the map frame, like the references.
- Strip all axes ticks/spines (`ax.set_axis_off()`), add a bold title ("Parcel Map" / "Zoning Map").
- Zoning map: color parcels by zoning district (categorical colormap), draw district text labels at polygon centroids, and mark the subject with an unfilled circle instead of a fill.
- Label bounding streets if street geometry is easy to get; otherwise skip for MVP (don't block on it).

## CLI
```
python -m sf_demonstrator.cli \
  --address "2640 Steiner St" \
  [--dr-address "2385 Broadway"] \   # optional second (green) highlight
  --output exhibits.pdf
```
Also accept `--blklot 0123/045` to bypass geocoding.

## Build order (milestones)
1. **M0 — Endpoints.** Verify and record the parcel + zoning data sources in `config.py`. Write a throwaway script that fetches one known parcel by block/lot and prints its geometry. **Done when:** you can retrieve a single SF parcel polygon as a shapely geometry.
2. **M1 — Geocode + context fetch.** Address → subject parcel; bbox → neighbor parcels GeoDataFrame. **Done when:** `geocode("2301 Steiner St")` returns the right block/lot and you can fetch its neighbors.
3. **M2 — Parcel map.** Render the annotated parcel map to a single PNG matching the reference look (highlight + black callout + arrow + title). **Done when:** the PNG is visually recognizable as a DR parcel exhibit.
4. **M3 — Zoning map.** Render the zoning exhibit (shaded districts + labels + subject marker). **Done when:** zoning districts are correctly colored/labeled for the test address.
5. **M4 — PDF assembly + CLI.** Wire `cli.py` to produce a multi-page PDF (one exhibit per page) and support the optional second highlight. **Done when:** one command produces `exhibits.pdf`.
6. **M5 (stretch) — Sanborn.** Honest warning: Sanborn maps are georeferenced **raster scans**, not vector. Don't try to auto-fetch from PIM in a hackathon. Instead support `--sanborn path/to/scan.png --sanborn-bbox <coords>` so the user supplies a scan + its georeferencing, and overlay a semi-transparent highlight rectangle on the subject parcel's location. Skip entirely if M1–M4 aren't solid.

## Test address
Use **2640 Steiner St** (Broadway/Steiner) as the primary fixture — it's a real corner lot and good for visual checks. Save expected outputs in `tests/` as reference images for eyeballing, not strict pixel assertions.

## Non-goals (do NOT scope-creep into these)
- No web UI, no React, no server.
- No LLM calls anywhere in the core pipeline.
- No nationwide / multi-city support — SF only. (Every jurisdiction's data is different; generalizing is out of scope.)
- No aerial photos or context-photo exhibits for MVP.
- No pixel-perfect match to the city's PowerPoint output — "clearly recognizable as the same kind of exhibit" is the bar.
- No auth-gated or paid data sources (Regrid, Gridics, etc.) — public SF data only.

## Definition of done
Running the CLI on the test address produces a clean multi-page PDF containing a labeled, highlighted Parcel Map and Zoning Map that a planner would recognize as DR demonstratives, generated in under ~10 seconds with no manual editing.
