"""Smoke test: end-to-end PDF generation for the fixture address.

Hits the live DataSF API on purpose — this is a hackathon project and we want
to catch endpoint regressions.
"""
from __future__ import annotations

from pathlib import Path

from sf_demonstrator import exhibits, geocode


def test_geocode_fixture():
    s = geocode.geocode("2302 Steiner St")
    assert s.blklot == "0611018"
    assert "STEINER" in s.address.upper()
    assert not s.snapped
    assert len(s.parcel) == 1


def test_geocode_snaps_to_nearest_when_address_missing():
    # 2301 Steiner is not a real parcel; expect a snap to the nearest same-parity match.
    s = geocode.geocode("2301 Steiner St")
    assert s.snapped is True
    assert s.parcel.iloc[0]["from_address_num"]  # got *some* parcel


def test_build_pdf(tmp_path: Path):
    out = tmp_path / "exhibits.pdf"
    report = exhibits.build_pdf(
        address="2302 Steiner St", blklot=None, dr_address=None, output=out,
    )
    assert out.exists() and out.stat().st_size > 5_000
    assert report["subject_blklot"] == "0611018"
    assert report["parcels_in_context"] > 10
    assert report["zoning_polys"] >= 1
