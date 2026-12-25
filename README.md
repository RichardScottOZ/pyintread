# pyintread — Clean-Room Intrepid Geophysics Database Reader

> [!IMPORTANT]
> **Clean-Room & Non-Affiliation Notice**
>
> `pyintread` is an independent, **clean-room**, **read-only** open-source pure-Python library for reading legacy and modern **Intrepid Geophysics** line and point databases (`..DIR`, `.PD`, `.PD.vec`, `.isi`, `INDEX.PD`, `SurveyInfo`) archived in public government mineral-exploration repositories.
>
> - **Not affiliated with or endorsed by Intrepid Geophysics.** "Intrepid" and "Intrepid Geophysics" are trademarks of Intrepid Geophysics Pty Ltd.
> - **Zero proprietary software or code used.** All format documentation and parsing logic were derived strictly by inspecting publicly archived statutory government geophysical surveys (South Australia SARIG / GSSA) and cross-validating against paired ASEG-GDF2 (`.dat`/`.dfn`) exports — with no Intrepid installation, SDK, binaries, or decompilation.
> - **Strictly read-only.** Reads Intrepid databases and exports them to open formats (`.csv`, `.parquet`, `.geojson`, `.geoh5`); it does not write or modify proprietary Intrepid database files.
> - **No warranties / archival & interoperability use only.** Provided under the MIT License as-is for data preservation, geoscientific research, and open-data interoperability.
>
> *Note:* Intrepid / ER Mapper 2D raster grids (`.ers` header + binary raster) are already natively supported by **GDAL** (`ERS`). `pyintread` covers Intrepid's **multi-file line and point vector databases** (`..DIR`, `.PD`, `.PD.vec`, `.isi`, `INDEX.PD`).

---

## Visual Showcase (Decoded Directly From Public Government Intrepid Databases)

1. **Top-Left — SA SARIG `2013SA035_GPMag_DS` (Ground Magnetics):** 20 survey lines (**21,606 samples × 13 channels** including `IEEE8ByteReal`, `GroupBy` `LINE`, and fixed-width `Character` strings `Project`/`Operator`/`Area`). Verified 100% row-for-row against the paired ASEG-GDF2 witness `2013SA035_GPMag_ASCII.dat` (**0 string mismatches**, exact numeric agreement to ASCII decimal rounding).
2. **Top-Right — SA SARIG `2013SA037_GPMag_DS` (Robins Rise Ground Mag):** 54 survey lines (**7,369 samples × 19 channels** including `Signed32BitInteger` `ddmmyy`/`HHMMSS`, `IEEE8ByteReal` `DRIFT_CORRECTED`, and `Character` `EL`).
3. **Bottom-Left — SA SARIG `2007SA270_AEEM_DS` (Airborne EM Conductivity Depth):** 81 lines (**805,368 samples**) decoded directly from `Conductivity.PD`, `Depth.PD`, `Distance.PD`, and `Signed32BitInteger` `GroupBy` `LINE.PD`.
4. **Bottom-Right — SA SARIG `2006SA014_BLOCK2_MAG_DS` (Airborne Mag):** 39 flight lines (**79,403 samples × 30 channels** including `String` `rt.PD` and `IEEE8ByteReal` `tielevmag.PD`).

![Intrepid Geophysics database decoding and witness validation showcase](examples/figures/intrepid_db_showcase.png)

---

## Supported Intrepid Database Features & Verification Status

| Feature / Component | Format Details | Status | Verified Public Corpus |
| :--- | :--- | :--- | :--- |
| **Directory Discovery** | Opens `<name>_DS/` directory, `<name>_DS..DIR` marker, `<name>_DS.isi`, or any `.PD`/`.vec` file | **Supported** | 5 real SA SARIG databases (**2,893,204 samples**, **74 `.PD` files**, `0 B` remainder) |
| **Line & Point Databases** | `INDEX.PD` (`NrOfBands=4` `<4i`: start offset, count, aux, active flag) + `GroupBy` per-line channels + flat `Point` datasets | **Supported (0 B tail)** | `2013SA035` (20 lines), `2013SA037` (54 lines), `2007SA270` (81 lines), `2006SA014` Block 1 (292 lines) & Block 2 (39 lines) |
| **Cell Types & Endianness** | `IEEE8ByteReal`, `IEEE4ByteReal`, `Signed/Unsigned 8/16/32-bit Integer`, `Character`, `String` (auto width from `.PD` header `0xB4`); `LSBFirst` & `MSBFirst`; multi-band (`NrOfBands >= 1`) | **Supported** | Verified on `IEEE8ByteReal`, `Signed32BitInteger`, `Character`, `String`, plus offline synthetic `IEEE4ByteReal`, `MSBFirst`, `Point`, and multi-band tests |
| **Metadata & Aliases** | Parses `.PD.vec` (`DatasetHeader`, `VectorInfo`, `CoordinateSpace`, `FormatInfo`), `.isi` (`MetaData`), `SurveyInfo` (`Alias`: `X`, `Y`, `LineNumber`), and 512 B `.PD` binary header | **Supported** | Exact CRS (`MGA53`/`GDA94`, `GEODETIC`/`GDA2020`, `LAM_SAUST`) & alias resolution |
| **Open Exports** | `.csv` & `.geojson` (zero dependencies), `.parquet` (`pyarrow`), `.geoh5` (`geoh5py`) | **Supported** | CLI + Python API verified across all 4 export formats |

Full byte-level format notes live in [`FORMATS.md`](FORMATS.md) and public archive provenance in [`docs/provenance.md`](docs/provenance.md).

---

## Installation

Pure Python (`>=3.10`) with **zero mandatory dependencies** for core reading, CSV, and GeoJSON export:

```bash
git clone https://github.com/RichardScottOZ/pyintread.git
cd pyintread
pip install -e .
```

For optional `.parquet` / `.geoh5` exports and test tooling:

```bash
pip install -e ".[export,dev]"
```

---

## Python API Quick Start

```python
from pyintread import export_geojson, export_parquet, read_intrepid

# Open by directory, ..DIR marker, or .isi metadata file
db = read_intrepid("intrepid_samples/sa_2013sa035/.../2013SA035_GPMag_DS")
print(db.name, db.n_lines, "lines,", db.n_samples, "samples,", db.crs_info)
print("Channels:", db.channel_names)

# Read a single channel (or one survey line)
tmi = db.read_channel("TMI")
line0 = db.read_line(0, channels=["LINE", "GDA_E", "GDA_N", "TMI"])

# Export to Parquet or GeoJSON survey lines
export_parquet(db, "out/2013sa035.parquet")
export_geojson(db, "out/2013sa035_lines.geojson", decimate=5)
```

---

## CLI Runbook

```bash
# 1. Summarize an Intrepid database
pyintread info intrepid_samples/sa_2013sa035/.../2013SA035_GPMag_DS

# 2. Export to Parquet, CSV, GeoJSON (survey lines), or GeoH5 (Points)
pyintread convert intrepid_samples/sa_2013sa035/.../2013SA035_GPMag_DS -o out/2013sa035.parquet
pyintread convert intrepid_samples/sa_2013sa035/.../2013SA035_GPMag_DS -o out/2013sa035.geojson --decimate 5

# 3. Privacy-safe structural anomaly scan (never prints filenames, paths, channel names, or values)
python -m pyintread.unseen intrepid_samples/
```

---

## Development & Testing

```bash
ruff check .
pytest -v
```

`tests/test_synthetic.py` runs completely offline with zero external files (used in GitHub Actions CI). Run `python fetch_intrepid_samples.py` to populate `intrepid_samples/` locally for `tests/test_integration_samples.py`.

---

## Related Open-Source Geological & Geophysical Format Readers

- [`jcapriot/pygdb`](https://github.com/jcapriot/pygdb) ([fork](https://github.com/RichardScottOZ/pygdb)) — Clean-room Geosoft `.gdb` / `.grd` / `.geosoft_voxel` / `.geosoft_surface` / `.geosoft_3dv` / `.map`
- [`pysrfread`](https://github.com/RichardScottOZ/pysrfread) — Clean-room Golden Software Surfer `.srf` reader
- [`pyemread`](https://github.com/RichardScottOZ/pyemread) — Ground & borehole EM / IP / MT survey reader (`.tem`, `.pem`, `.sdm`, `.dmp`, `.gdd`, `.ip`, `.inv`, MIMDAS `.cnv`)
- [`pywclread`](https://github.com/RichardScottOZ/pywclread) — Clean-room ALT WellCAD binary `.wcl` borehole log reader
- [`pyfosread`](https://github.com/RichardScottOZ/pyfosread) — Clean-room Integrated Spectronics PIMA SWIR `.fos` spectral reader
- [`pylfread`](https://github.com/RichardScottOZ/pylfread) — Clean-room Seequent Leapfrog `.lfview` / `.lfm` / `.msh`
- [`pymmread`](https://github.com/RichardScottOZ/pymmread) — Clean-room Micromine `.tridb` / `.tdb` / `.dhdb` / `.grd` / `.dat`
- [`pysrread`](https://github.com/RichardScottOZ/pysrread) — Clean-room GEOVIA Surpac `.str` / `.dtm` / `.mdl`
- [`pyvnread`](https://github.com/RichardScottOZ/pyvnread) — Clean-room Maptek Vulcan `.00t` / `.bmf` / `.isis` / `.srg`/`.sfg`/`.tkg`/`.tpg` grids / `.arch_d` / `.dg1`
- [`pygocad`](https://github.com/RichardScottOZ/pygocad) — GOCAD / SKUA `.ts` / `.sg` / `.vo` / `.pl` / `.vs`
