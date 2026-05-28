"""CLI entrypoint."""
from __future__ import annotations

from pathlib import Path

import click

from . import exhibits


@click.command()
@click.option("--address", type=str, default=None, help='e.g. "2302 Steiner St"')
@click.option("--blklot", type=str, default=None, help="Bypass geocoding, e.g. 0611018")
@click.option("--dr-address", type=str, default=None,
              help='Optional second (green) highlight for DR requestor property')
@click.option("--output", type=click.Path(dir_okay=False, path_type=Path),
              default=Path("exhibits.pdf"), show_default=True)
@click.option("--buffer-ft", type=float, default=250.0, show_default=True,
              help="Context radius in feet around subject parcel(s)")
@click.option("--no-sanborn", is_flag=True, default=False,
              help="Skip the Sanborn map page (auto-fetched from SF Planning by default)")
def main(address, blklot, dr_address, output, buffer_ft, no_sanborn):
    """Generate SF DR demonstrative exhibits (Parcel Map + Zoning Map) as a PDF."""
    if not address and not blklot:
        raise click.UsageError("Must provide --address or --blklot")
    report = exhibits.build_pdf(
        address=address, blklot=blklot, dr_address=dr_address,
        output=output, buffer_ft=buffer_ft,
        include_sanborn=not no_sanborn,
    )
    click.echo(f"Wrote {report['output']}")
    click.echo(f"  Subject:  {report['subject_address']} (blklot {report['subject_blklot']})"
               + (" [snapped to nearest parcel]" if report['subject_snapped'] else ""))
    if report['dr_blklot']:
        click.echo(f"  DR:       {report['dr_address']} (blklot {report['dr_blklot']})")
    click.echo(f"  Context:  {report['parcels_in_context']} parcels, "
               f"{report['zoning_polys']} zoning polys, "
               f"{report.get('streets_in_view', 0)} street segments")
    sanborn = report.get("sanborn")
    if sanborn:
        for page in sanborn["pages"]:
            if page["status"] == "ok":
                click.echo(f"  Sanborn:  block {page['block']} -> {page['mapfile']}")
            else:
                click.echo(f"  Sanborn:  block {page['block']} -> {page['status']}")


if __name__ == "__main__":
    main()
