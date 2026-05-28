# SF Planning Demonstrative Generator

A lightweight, automated tool to generate the standard multipart demonstrative maps required for San Francisco Planning Commission hearings and Discretionary Review (DR) packets. 

Instead of manually pulling and annotating Assessor, Sanborn, and Zoning maps, this tool ingests property coordinates and automatically layers the required alignment arrows and high-contrast labels.

_**Disclaimer:** This code was written by Claude Code at a hackathon. Make sure to check the exhibits it generates before presenting them to the SF Planning Commission._

---

## 📸 Sample Outputs

The tool automatically generates the required visual views for a hearing. Below are examples of the output:

<div align="center">
  <img src="./assets/1924KirkhamParcel.png" width="620" alt="Parcel Map Exhibit">
  <br>
  <i>Automated parcel mapping showing the Subject Property.</i>
</div>

<br>

<div align="center">
  <img src="./assets/1924KirkhamZoning.png" width="620" alt="Zoning Map Exhibit">
  <br>
  <i>SF zoning map with lot highlighting and boundary colors.</i>
</div>

<br>

<div align="center">
  <img src="./assets/1924KirkhamSanborn.jpg" width="620" alt="Sanborn Map Exhibit">
  <br>
  <i>Historic Sanborn Map containing the lot in question.</i>
</div>

<br>

<div align="center">
  <img src="./assets/551PanoramaParcel.png" width="620" alt="Parcel Map with DR Requestor Exhibit">
  <br>
  <i>You can even label multiple lots. Useful for discretionary review hearings!</i>
</div>

---

## 🚀 Features
* **Automated Map Retrieval:** Generates Parcel, Sanborn, and Zoning maps for any SF address.
* **Highlighted Annotation:** Programmatically draws the exact required labeling format (heavy black text boxes, red alignment arrows).

## 💻 Quickstart

Clone the repository and install the dependencies:

```bash
git clone git@github.com:mikepink/sf-planning-exhibits.git
cd sf-planning-exhibits
```

# site-exhibits

Generate the standard "demonstrative" exhibits for SF Planning Discretionary
Review packets — a Parcel Map and a Zoning Map with the subject property
highlighted and a callout box + arrow — as a print-ready multi-page PDF.

Pulls parcel and zoning polygons from DataSF (Socrata):
- Parcels: `acdm-wktn`
- Zoning:  `3i4a-hu95`

## Quick start

```bash
uv sync
uv run site-exhibits --address "653 Dolores St" --output exhibits.pdf
```

Optional second highlight (DR requestor parcel, drawn in green):

```bash
uv run site-exhibits \
  --address "653 Dolores St" \
  --dr-address "3683 19th St" \
  --output exhibits.pdf
```

Bypass geocoding when you already know the parcel:

```bash
uv run site-exhibits --blklot 0787001 --output exhibits.pdf
```

## Notes

- Geocoding is address-range based (uses DataSF `from_address_num`/`to_address_num`
  and same-parity matching). Misses snap to the nearest parcel on the same street;
  the CLI tells you when this happens.
- All plotting is reprojected to EPSG:2227 (CA State Plane III, US ft) so
  aspect ratio is true to scale.

## Tests

```bash
uv run pytest -q
```

Tests hit the live DataSF API to catch endpoint regressions.
