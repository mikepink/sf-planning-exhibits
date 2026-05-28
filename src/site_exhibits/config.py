"""Verified data endpoints and rendering constants.

Endpoints verified 2026-05-27 against data.sfgov.org Socrata catalog.
"""

# Socrata (SODA 2.1) base
DATASF_BASE = "https://data.sfgov.org/resource"

# Parcels - Active and Retired (DataSF id: acdm-wktn)
# Carries: blklot, mapblklot, from_address_num, to_address_num, street_name,
# street_type, zoning_district, zoning_code, active, the_geom (MultiPolygon, WGS84).
PARCELS_RESOURCE = "acdm-wktn"

# Zoning Map (DataSF id: 3i4a-hu95)
# Carries: zoning_sim, zoning, districtna, gen, codesectio, the_geom.
ZONING_RESOURCE = "3i4a-hu95"

# Streets - Active and Retired (DataSF id: 3psu-pn9h)
# Carries: street, st_type, streetname, line (LineString in WGS84).
STREETS_RESOURCE = "3psu-pn9h"

# SF Planning ArcGIS server. Their Sanborn coverage layer lives on a
# token-protected service (PIM_v33), but the public PIM webapp uses a
# server-side proxy at /proxy/DotNet/proxy.ashx that injects the token for
# anonymous browsers; we use that same proxy. Sanborn PDFs themselves are
# hosted at https://sfplanninggis.org/sanborns/<MAPFILE> with no auth.
SFPLANNING_PROXY = "https://sfplanninggis.org/proxy/DotNet/proxy.ashx"
SANBORN_LAYER_URL = (
    "https://sfplanninggis.org/arcgiswa/rest/services/PIM_v33/MapServer/26"
)
SANBORN_PDF_BASE = "https://sfplanninggis.org/sanborns"

# CRS: source data is WGS84 (EPSG:4326). For plotting, project to CA State Plane
# III (US ft), EPSG:2227, so distances and aspect are correct in feet.
SOURCE_CRS = "EPSG:4326"
PROJECTED_CRS = "EPSG:2227"

# Bounding-box buffer around subject for "context" parcels (feet).
CONTEXT_BUFFER_FT = 250.0

# Request page size for Socrata; 5000 is plenty for a single block buffer.
SOCRATA_LIMIT = 5000

# Render style.
PARCEL_EDGE = "black"
PARCEL_FILL = "white"
PARCEL_LW = 0.6
SUBJECT_FILL = "red"
SUBJECT_ALPHA = 0.40
DR_FILL = "green"
DR_ALPHA = 0.40

CALLOUT_BOX = dict(boxstyle="square,pad=0.35", fc="black", ec="black")
CALLOUT_TEXT_KW = dict(
    color="white",
    fontweight="bold",
    fontsize=10,
    ha="center",
    va="center",
    family="sans-serif",
)
CALLOUT_ARROW = dict(arrowstyle="-|>", color="black", lw=1.8, shrinkA=2, shrinkB=2)
