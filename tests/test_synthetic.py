"""Offline synthetic unit tests for pyintread (no external data required)."""

from __future__ import annotations

import json
import struct
from pathlib import Path

import pytest

from pyintread import (
    DEFAULT_PD_HEADER_SIZE,
    UnseenTracker,
    export_csv,
    export_geoh5,
    export_geojson,
    export_parquet,
    read_intrepid,
    read_pd_file,
)
from pyintread.cli import main as cli_main
from pyintread.unseen import main as unseen_main
from pyintread.unseen import scan_path


def _make_pd_header(
    *,
    n_cells: int,
    n_lines: int,
    n_bands: int,
    type_code: int,
    bit_width: int,
    storage_mode: int = 2,
    byte_order: str = "LSBFirst",
) -> bytes:
    bo = ">" if byte_order == "MSBFirst" else "<"
    hdr = bytearray(DEFAULT_PD_HEADER_SIZE)
    struct.pack_into(f"{bo}3H", hdr, 0x40, min(n_cells, 65535), min(n_lines, 65535), n_bands)
    struct.pack_into(f"{bo}H", hdr, 0x90, 1002)
    struct.pack_into(f"{bo}H", hdr, 0x92, type_code)
    struct.pack_into(f"{bo}H", hdr, 0x9C, storage_mode)
    struct.pack_into(f"{bo}H", hdr, 0x9E, DEFAULT_PD_HEADER_SIZE)
    struct.pack_into(f"{bo}H", hdr, 0xAE, 0x4F4B)
    struct.pack_into(f"{bo}H", hdr, 0xB2, 0x5031)
    struct.pack_into(f"{bo}H", hdr, 0xB4, bit_width)
    struct.pack_into(f"{bo}H", hdr, 0xB6, storage_mode)
    hdr[0x156 : 0x156 + 24] = b"INDEX".ljust(24, b" ")
    struct.pack_into(f"{bo}3I", hdr, 0x1B2, n_cells, n_lines, n_bands)
    struct.pack_into(f"{bo}I", hdr, 0x1C4, 21121993)
    return bytes(hdr)


def _write_vec(
    path: Path,
    *,
    data_type: str,
    byte_order: str,
    cell_type: str,
    n_cells: int,
    n_lines: int,
    n_bands: int = 1,
    null_value: str | None = None,
    projection: str = "",
    datum: str = "",
) -> None:
    null_line = f"\t\tNullCellValue = {null_value}\n" if null_value is not None else ""
    cs_block = ""
    if projection or datum:
        cs_block = (
            "\tCoordinateSpace Begin\n"
            f'\t\tDatum = "{datum}"\n'
            f'\t\tProjection = "{projection}"\n'
            '\t\tCoordinateType = EN\n'
            '\t\tUnits = "METERS"\n'
            "\tCoordinateSpace End\n"
        )
    text = (
        "DatasetHeader Begin\n"
        f"\tDataType = {data_type}\n"
        f"\tByteOrder = {byte_order}\n"
        f"{cs_block}"
        "\tVectorInfo Begin\n"
        f"\t\tCellType = {cell_type}\n"
        f"{null_line}"
        f"\t\tNrOfLines = {n_lines}\n"
        f"\t\tNrOfCellsPerLine = {n_cells}\n"
        f"\t\tNrOfBands = {n_bands}\n"
        "\tVectorInfo End\n"
        "DatasetHeader End\n"
    )
    path.write_text(text, encoding="ascii")


def _build_synthetic_line_db(root: Path, name: str = "SYNTH_MAG_DS", byte_order: str = "LSBFirst") -> Path:
    bo = ">" if byte_order == "MSBFirst" else "<"
    ds = root / name
    ds.mkdir(parents=True, exist_ok=True)
    (root / f"{name}..DIR").write_bytes(b"")
    (root / f"{name}.isi").write_text(
        'MetaData Begin\n'
        '\tVersion = "Synthetic Intrepid v6.5"\n'
        '\tLINE Begin\n'
        '\t\tGroupBy = yes\n'
        '\t\tAlias = LineNumber\n'
        '\tLINE End\n'
        'MetaData End\n',
        encoding="ascii",
    )
    (ds / "SurveyInfo").write_text(
        "Alias Begin\n\tX = East\n\tY = North\n\tLineNumber = LINE\nAlias End\n",
        encoding="ascii",
    )

    # 2 lines: line 0 has 3 samples (0..2), line 1 has 2 samples (3..4)
    idx_payload = struct.pack(f"{bo}4i", 0, 3, 0, 1) + struct.pack(f"{bo}4i", 3, 2, 0, 1)
    (ds / "INDEX.PD").write_bytes(
        _make_pd_header(n_cells=1, n_lines=2, n_bands=4, type_code=2, bit_width=32, storage_mode=1, byte_order=byte_order)
        + idx_payload
    )
    _write_vec(ds / "INDEX.vec", data_type="Point", byte_order=byte_order, cell_type="Signed32BitInteger", n_cells=1, n_lines=2, n_bands=4)

    # GroupBy LINE channel (2 int32 values: 100, 200)
    (ds / "LINE.PD").write_bytes(
        _make_pd_header(n_cells=1, n_lines=2, n_bands=1, type_code=2, bit_width=32, storage_mode=1, byte_order=byte_order)
        + struct.pack(f"{bo}2i", 100, 200)
    )
    _write_vec(ds / "LINE.PD.vec", data_type="Line", byte_order=byte_order, cell_type="Signed32BitInteger", n_cells=1, n_lines=2)

    # East / North (IEEE8ByteReal)
    easts = [500000.0, 500010.0, 500020.0, 500100.0, 500110.0]
    norths = [6500000.0, 6500000.0, 6500000.0, 6500050.0, 6500050.0]
    (ds / "East.PD").write_bytes(
        _make_pd_header(n_cells=5, n_lines=2, n_bands=1, type_code=3, bit_width=64, byte_order=byte_order)
        + struct.pack(f"{bo}5d", *easts)
    )
    _write_vec(ds / "East.PD.vec", data_type="Line", byte_order=byte_order, cell_type="IEEE8ByteReal", n_cells=5, n_lines=2, projection="MGA53", datum="GDA94")

    (ds / "North.PD").write_bytes(
        _make_pd_header(n_cells=5, n_lines=2, n_bands=1, type_code=3, bit_width=64, byte_order=byte_order)
        + struct.pack(f"{bo}5d", *norths)
    )
    _write_vec(ds / "North.PD.vec", data_type="Line", byte_order=byte_order, cell_type="IEEE8ByteReal", n_cells=5, n_lines=2, projection="MGA53", datum="GDA94")

    # TMI (IEEE4ByteReal with Intrepid null sentinel)
    tmis = [55100.5, -5.0e37, 55120.25, 55200.0, 55210.75]
    (ds / "TMI.PD").write_bytes(
        _make_pd_header(n_cells=5, n_lines=2, n_bands=1, type_code=1, bit_width=32, byte_order=byte_order)
        + struct.pack(f"{bo}5f", *tmis)
    )
    _write_vec(ds / "TMI.PD.vec", data_type="Line", byte_order=byte_order, cell_type="IEEE4ByteReal", n_cells=5, n_lines=2, null_value="-5.0E+37")

    # Fixed-width Character channel (6 bytes = 48 bits)
    codes = [b"EL001 ", b"EL001 ", b"EL001\x00", b"EL002 ", b"EL002 "]
    (ds / "Tenement.PD").write_bytes(
        _make_pd_header(n_cells=5, n_lines=2, n_bands=1, type_code=6, bit_width=48, byte_order=byte_order)
        + b"".join(codes)
    )
    _write_vec(ds / "Tenement.PD.vec", data_type="Line", byte_order=byte_order, cell_type="Character", n_cells=5, n_lines=2)

    # Fixed-width String channel (4 bytes = 32 bits)
    tags = [b"MAG ", b"MAG ", b"MAG ", b"TIE ", b"TIE "]
    (ds / "rt.PD").write_bytes(
        _make_pd_header(n_cells=5, n_lines=2, n_bands=1, type_code=6, bit_width=32, byte_order=byte_order)
        + b"".join(tags)
    )
    _write_vec(ds / "rt.PD.vec", data_type="Line", byte_order=byte_order, cell_type="String", n_cells=5, n_lines=2)

    # Multi-band numeric channel (NrOfBands=3)
    vec3 = [(1.0, 2.0, 3.0), (4.0, 5.0, 6.0), (7.0, 8.0, 9.0), (10.0, 11.0, 12.0), (13.0, 14.0, 15.0)]
    flat3 = [x for tup in vec3 for x in tup]
    (ds / "Flux.PD").write_bytes(
        _make_pd_header(n_cells=5, n_lines=2, n_bands=3, type_code=1, bit_width=32, byte_order=byte_order)
        + struct.pack(f"{bo}15f", *flat3)
    )
    _write_vec(ds / "Flux.PD.vec", data_type="Line", byte_order=byte_order, cell_type="IEEE4ByteReal", n_cells=5, n_lines=2, n_bands=3)
    return ds


@pytest.mark.parametrize("byte_order", ["LSBFirst", "MSBFirst"])
def test_synthetic_line_database_both_endians(tmp_path: Path, byte_order: str) -> None:
    ds = _build_synthetic_line_db(tmp_path, name=f"SYNTH_{byte_order}_DS", byte_order=byte_order)

    # Open via directory, ..DIR marker, and .isi file
    db_dir = read_intrepid(ds)
    db_marker = read_intrepid(tmp_path / f"{ds.name}..DIR")
    db_isi = read_intrepid(tmp_path / f"{ds.name}.isi")
    assert db_dir.name == db_marker.name == db_isi.name == ds.name

    assert db_dir.data_type == "Line"
    assert db_dir.n_lines == 2
    assert db_dir.n_samples == 5
    assert db_dir.x_channel == "East"
    assert db_dir.y_channel == "North"
    assert db_dir.line_channel == "LINE"
    assert db_dir.crs_info["projection"] == "MGA53"
    assert db_dir.crs_info["datum"] == "GDA94"
    assert [li.line_id for li in db_dir.line_index] == [100, 200]

    # Null sentinel conversion
    tmi = db_dir.read_channel("TMI", null_as_none=True)
    assert tmi[0] == pytest.approx(55100.5)
    assert tmi[1] is None
    assert tmi[4] == pytest.approx(55210.75)

    # Character & String decoding
    assert db_dir.read_channel("Tenement") == ["EL001", "EL001", "EL001", "EL002", "EL002"]
    assert db_dir.read_channel("rt") == ["MAG", "MAG", "MAG", "TIE", "TIE"]

    # Multi-band channel
    flux = db_dir.read_channel("Flux")
    assert len(flux) == 5
    assert flux[0] == (1.0, 2.0, 3.0)
    assert flux[4] == (13.0, 14.0, 15.0)

    # GroupBy broadcast via read_line and iter_rows
    line1 = db_dir.read_line(1, channels=["LINE", "East", "rt"])
    assert line1["LINE"] == [200, 200]
    assert list(line1["East"]) == [500100.0, 500110.0]
    assert line1["rt"] == ["TIE", "TIE"]

    rows = list(db_dir.iter_rows(channels=["LINE", "TMI", "Tenement"]))
    assert len(rows) == 5
    assert [r["LINE"] for r in rows] == [100, 100, 100, 200, 200]
    assert rows[1]["TMI"] is None


def test_point_database_and_standalone_pd(tmp_path: Path) -> None:
    ds = tmp_path / "GRAV_PT_DS"
    ds.mkdir()
    vals = [10.5, 20.5, 30.5, 40.5]
    (ds / "Bouguer.PD").write_bytes(
        _make_pd_header(n_cells=4, n_lines=1, n_bands=1, type_code=3, bit_width=64, storage_mode=1)
        + struct.pack("<4d", *vals)
    )
    # Test reading standalone .PD without a .vec file (header fallback)
    meta, decoded = read_pd_file(ds / "Bouguer.PD")
    assert meta.cell_type == "IEEE8ByteReal"
    assert meta.eof_remainder_bytes == 0
    assert list(decoded) == vals

    db = read_intrepid(ds)
    assert db.data_type == "Point"
    assert db.n_lines == 0
    assert db.n_samples == 4
    assert len(list(db.iter_rows())) == 4


def test_non_intrepid_dir_rejected(tmp_path: Path) -> None:
    arc_dir = tmp_path / "arc.dir"
    arc_dir.write_bytes(b"")
    with pytest.raises(ValueError, match="ArcInfo/system"):
        read_intrepid(arc_dir)


def test_exporters_and_cli(tmp_path: Path) -> None:
    ds = _build_synthetic_line_db(tmp_path, name="EXPORT_DS")
    db = read_intrepid(ds)

    csv_out = export_csv(db, tmp_path / "out.csv", channels=["LINE", "East", "North", "TMI", "Tenement"])
    csv_lines = csv_out.read_text(encoding="utf-8").splitlines()
    assert len(csv_lines) == 6
    assert csv_lines[0] == "LINE,East,North,TMI,Tenement"

    gj_out = export_geojson(db, tmp_path / "out.geojson")
    gj = json.loads(gj_out.read_text(encoding="utf-8"))
    assert gj["type"] == "FeatureCollection"
    assert len(gj["features"]) == 2
    assert gj["features"][0]["geometry"]["type"] == "LineString"
    assert gj["features"][0]["properties"]["line_id"] == 100

    pq = pytest.importorskip("pyarrow.parquet")
    pq_out = export_parquet(db, tmp_path / "out.parquet", channels=["LINE", "East", "North", "TMI", "Tenement"])
    tbl = pq.read_table(str(pq_out))
    assert tbl.num_rows == 5
    assert tbl.column_names == ["LINE", "East", "North", "TMI", "Tenement"]

    pytest.importorskip("geoh5py")
    h5_out = export_geoh5(db, tmp_path / "out.geoh5", channels=["LINE", "TMI"])
    assert h5_out.exists() and h5_out.stat().st_size > 0

    assert cli_main(["info", str(ds)]) == 0
    assert cli_main(["convert", str(ds), "-o", str(tmp_path / "cli.csv"), "--limit", "3"]) == 0
    assert len((tmp_path / "cli.csv").read_text(encoding="utf-8").splitlines()) == 4


def test_unseen_privacy_guarantee(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    secret_folder = tmp_path / "CONFIDENTIAL_PROSPECT_XYZ99"
    ds = _build_synthetic_line_db(secret_folder, name="SECRET_OREBODY_DS")
    trk = UnseenTracker()
    scan_path(secret_folder, tracker=trk)
    assert trk.db_count == 1
    assert trk.total_events == 0
    assert trk.total_remainder_bytes == 0

    rc = unseen_main([str(ds)])
    assert rc == 0
    out = capsys.readouterr().out
    for forbidden in ("CONFIDENTIAL", "PROSPECT", "XYZ99", "SECRET_OREBODY", "Tenement", "EL001", "500000"):
        assert forbidden not in out
