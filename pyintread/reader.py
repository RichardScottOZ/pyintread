"""Clean-room, read-only pure-Python reader for Intrepid Geophysics databases.

An Intrepid Geophysics database consists of a directory (often paired with an
empty ``<name>..DIR`` marker file and a ``<name>.isi`` metadata file) holding:
- ``INDEX.PD`` + ``INDEX.vec`` (line start offsets and sample counts for ``Line`` databases)
- One ``<channel>.PD`` (512-byte binary header + packed binary channel payload)
  and ``<channel>.PD.vec`` (ER-Mapper-style ASCII header) per channel
- Optional ``SurveyInfo`` alias file (mapping ``X``, ``Y``, ``LineNumber``, etc.)
"""

from __future__ import annotations

import array
import math
import re
import struct
import sys
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ._tracker import UnseenTracker

DEFAULT_PD_HEADER_SIZE = 512

# Map Intrepid .vec CellType names -> (struct/array code, byte size)
_NUMERIC_CELL_TYPES: dict[str, tuple[str, int]] = {
    "IEEE8ByteReal": ("d", 8),
    "IEEE4ByteReal": ("f", 4),
    "Signed32BitInteger": ("i", 4),
    "Signed16BitInteger": ("h", 2),
    "Signed8BitInteger": ("b", 1),
    "Unsigned32BitInteger": ("I", 4),
    "Unsigned16BitInteger": ("H", 2),
    "Unsigned8BitInteger": ("B", 1),
}

# Fallback mapping from .PD header offset 0x92 type_code + bit_width when .vec is absent
_TYPECODE_FALLBACK: dict[tuple[int, int], str] = {
    (1, 32): "IEEE4ByteReal",
    (2, 32): "Signed32BitInteger",
    (2, 16): "Signed16BitInteger",
    (3, 64): "IEEE8ByteReal",
    (6, 0): "Character",
}

_STRING_CELL_TYPES = frozenset({"Character", "String"})


@dataclass(frozen=True)
class IntrepidLineInfo:
    """Single survey line entry decoded from ``INDEX.PD``."""

    line_index: int
    start_sample: int
    n_samples: int
    aux_flag: int
    active_flag: int
    line_id: float | int | str | None = None


@dataclass
class IntrepidChannelMeta:
    """Metadata for a single Intrepid ``.PD`` channel (combined from ``.PD``, ``.PD.vec``, and ``.isi``)."""

    name: str
    pd_path: Path
    vec_path: Path | None
    data_type: str  # "Line" or "Point"
    byte_order: str  # "LSBFirst" or "MSBFirst"
    cell_type: str  # e.g. "IEEE8ByteReal", "IEEE4ByteReal", "Signed32BitInteger", "Character", "String"
    bit_width: int
    byte_width: int
    n_bands: int
    n_lines_hdr: int
    n_cells_per_line_hdr: int
    header_size: int
    storage_mode: int  # 1 = direct / per-line (GroupBy), 2 = indexed / per-sample
    is_groupby: bool
    n_records: int
    eof_remainder_bytes: int
    null_value: float | int | None = None
    projection: str = ""
    datum: str = ""
    units: str = ""
    coordinate_type: str = ""
    alias: str = ""
    display_width: int | None = None
    display_decimals: int | None = None


def _parse_block_kv(text: str) -> dict[str, Any]:
    """Parse nested ER-Mapper / Intrepid ``Block Begin ... Block End`` ASCII files."""
    root: dict[str, Any] = {}
    stack: list[dict[str, Any]] = [root]
    in_brace = False
    for raw_ln in text.splitlines():
        ln = raw_ln.strip()
        if not ln or ln.startswith("#"):
            continue
        if in_brace:
            if "}" in ln:
                in_brace = False
            continue
        if ln.endswith("{"):
            in_brace = True
            continue
        if ln.endswith(" Begin"):
            bname = ln[: -len(" Begin")].strip()
            child: dict[str, Any] = {}
            stack[-1][bname] = child
            stack.append(child)
            continue
        if ln.endswith(" End"):
            if len(stack) > 1:
                stack.pop()
            continue
        m = re.match(r"^([A-Za-z0-9_.\-]+)\s*=\s*(.+)$", ln)
        if m:
            k = m.group(1).strip()
            v = m.group(2).strip().strip('"')
            stack[-1][k] = v
    return root


def _parse_null_value(raw: str | None, cell_type: str) -> float | int | None:
    if raw is None or raw == "":
        return None
    try:
        if "Integer" in cell_type:
            return int(float(raw))
        return float(raw)
    except ValueError:
        return None


def _detect_pd_endian(raw_hdr: bytes, vec_byte_order: str | None) -> str:
    if vec_byte_order in ("LSBFirst", "MSBFirst"):
        return vec_byte_order
    # Inspect header_size at 0x9E (512 == 0x0200) and magic "OK"/"KO" at 0xAE
    if len(raw_hdr) >= 0xB8:
        if struct.unpack_from("<H", raw_hdr, 0x9E)[0] == 512:
            return "LSBFirst"
        if struct.unpack_from(">H", raw_hdr, 0x9E)[0] == 512:
            return "MSBFirst"
    return "LSBFirst"


def _read_channel_meta(
    pd_path: Path,
    *,
    isi_channel: dict[str, Any] | None = None,
    alias: str = "",
    n_lines_db: int = 0,
    total_samples_db: int = 0,
    tracker: UnseenTracker | None = None,
) -> IntrepidChannelMeta:
    vec_path: Path | None = pd_path.parent / (pd_path.name + ".vec")
    if not vec_path.exists():
        alt = pd_path.with_suffix(".vec")
        vec_path = alt if alt.exists() else None

    vec_parsed = _parse_block_kv(vec_path.read_text(encoding="latin1", errors="replace")) if vec_path else {}
    dh = vec_parsed.get("DatasetHeader", vec_parsed)
    vi = dh.get("VectorInfo", {}) if isinstance(dh, dict) else {}
    cs = dh.get("CoordinateSpace", {}) if isinstance(dh, dict) else {}
    fi = dh.get("FormatInfo", {}) if isinstance(dh, dict) else {}

    file_size = pd_path.stat().st_size
    with pd_path.open("rb") as fh:
        raw_hdr = fh.read(DEFAULT_PD_HEADER_SIZE)
    if len(raw_hdr) < 0xC8:
        raise ValueError(f"Truncated Intrepid .PD header in {pd_path.name} ({len(raw_hdr)} B)")

    vec_bo = dh.get("ByteOrder") if isinstance(dh, dict) else None
    byte_order = _detect_pd_endian(raw_hdr, vec_bo or (isi_channel.get("ByteOrder") if isi_channel else None))
    bo = ">" if byte_order == "MSBFirst" else "<"

    hdr_size = struct.unpack_from(f"{bo}H", raw_hdr, 0x9E)[0]
    if hdr_size < 0xC8 or hdr_size > file_size:
        hdr_size = DEFAULT_PD_HEADER_SIZE
    tcode = struct.unpack_from(f"{bo}H", raw_hdr, 0x92)[0]
    bit_width = struct.unpack_from(f"{bo}H", raw_hdr, 0xB4)[0]
    storage_mode = struct.unpack_from(f"{bo}H", raw_hdr, 0xB6)[0]

    # 32-bit dimensions at 0x1B2..0x1BD (fall back to 16-bit at 0x40..0x45)
    n_cells_hdr = int(vi.get("NrOfCellsPerLine", 0)) or struct.unpack_from(f"{bo}I", raw_hdr, 0x1B2)[0]
    n_lines_hdr = int(vi.get("NrOfLines", 0)) or struct.unpack_from(f"{bo}I", raw_hdr, 0x1B6)[0]
    n_bands = int(vi.get("NrOfBands", 0)) or struct.unpack_from(f"{bo}I", raw_hdr, 0x1BA)[0] or 1

    cell_type = str(vi.get("CellType") or (isi_channel.get("DataType") if isi_channel else "") or "")
    if not cell_type:
        cell_type = _TYPECODE_FALLBACK.get((tcode, bit_width)) or _TYPECODE_FALLBACK.get((tcode, 0)) or f"Unknown_{tcode}"
        if tracker is not None and cell_type.startswith("Unknown_"):
            tracker.record("pd_unknown_typecode", f"tc={tcode},bits={bit_width}")

    if cell_type in _NUMERIC_CELL_TYPES:
        byte_width = _NUMERIC_CELL_TYPES[cell_type][1]
        if bit_width == 0:
            bit_width = byte_width * 8
    elif cell_type in _STRING_CELL_TYPES:
        if bit_width > 0 and bit_width % 8 == 0:
            byte_width = bit_width // 8
        elif isi_channel and "DataLength" in isi_channel:
            byte_width = max(1, int(isi_channel["DataLength"]) // 8)
            bit_width = byte_width * 8
        else:
            byte_width = int(fi.get("Width", 16))
            bit_width = byte_width * 8
    else:
        if tracker is not None:
            tracker.record("pd_unknown_celltype", cell_type)
        byte_width = max(1, bit_width // 8)

    data_type = str(dh.get("DataType", "Line")) if isinstance(dh, dict) else "Line"
    payload_bytes = max(0, file_size - hdr_size)
    rec_stride = byte_width * n_bands
    n_records = payload_bytes // rec_stride if rec_stride > 0 else 0
    eof_rem = payload_bytes % rec_stride if rec_stride > 0 else payload_bytes

    isi_grp = str(isi_channel.get("GroupBy", "")).lower() if isi_channel else ""
    is_groupby = (
        isi_grp == "yes"
        or (
            data_type == "Line"
            and n_lines_db > 0
            and n_records == n_lines_db
            and (storage_mode == 1 or n_cells_hdr == 1)
            and n_records != total_samples_db
        )
    )

    null_val = _parse_null_value(vi.get("NullCellValue"), cell_type)
    proj = str(cs.get("Projection") or (isi_channel.get("Projection") if isi_channel else "") or "")
    datum = str(cs.get("Datum") or (isi_channel.get("Datum") if isi_channel else "") or "")
    units = str(cs.get("Units") or "")
    ctype = str(cs.get("CoordinateType") or "")
    eff_alias = alias or str(isi_channel.get("Alias", "") if isi_channel else "")
    disp_w = int(fi["Width"]) if "Width" in fi and str(fi["Width"]).isdigit() else None
    disp_d = int(fi["Decimals"]) if "Decimals" in fi and str(fi["Decimals"]).isdigit() else None

    if tracker is not None:
        if eof_rem != 0:
            tracker.record("pd_nonzero_remainder", f"{cell_type}:rem={eof_rem}")
        tracker.count_channel(cell_type, remainder_bytes=eof_rem)

    return IntrepidChannelMeta(
        name=pd_path.stem,
        pd_path=pd_path,
        vec_path=vec_path,
        data_type=data_type,
        byte_order=byte_order,
        cell_type=cell_type,
        bit_width=bit_width,
        byte_width=byte_width,
        n_bands=n_bands,
        n_lines_hdr=n_lines_hdr,
        n_cells_per_line_hdr=n_cells_hdr,
        header_size=hdr_size,
        storage_mode=storage_mode,
        is_groupby=is_groupby,
        n_records=n_records,
        eof_remainder_bytes=eof_rem,
        null_value=null_val,
        projection=proj,
        datum=datum,
        units=units,
        coordinate_type=ctype,
        alias=eff_alias,
        display_width=disp_w,
        display_decimals=disp_d,
    )


def _decode_pd_values(
    meta: IntrepidChannelMeta,
    *,
    start: int = 0,
    count: int | None = None,
    null_as_none: bool = False,
) -> list[Any] | array.array:
    """Read raw binary records from a ``.PD`` file."""
    n_rec = meta.n_records if count is None else min(count, max(0, meta.n_records - start))
    if n_rec <= 0:
        return []
    stride = meta.byte_width * meta.n_bands
    byte_off = meta.header_size + start * stride
    byte_len = n_rec * stride

    with meta.pd_path.open("rb") as fh:
        fh.seek(byte_off)
        raw = fh.read(byte_len)

    if meta.cell_type in _STRING_CELL_TYPES:
        bw = meta.byte_width
        if meta.n_bands == 1:
            return [raw[i : i + bw].split(b"\x00", 1)[0].rstrip(b" ").decode("latin1", errors="replace") for i in range(0, len(raw), bw)]
        out_s: list[tuple[str, ...]] = []
        for r in range(n_rec):
            base = r * stride
            out_s.append(
                tuple(
                    raw[base + b * bw : base + (b + 1) * bw].split(b"\x00", 1)[0].rstrip(b" ").decode("latin1", errors="replace")
                    for b in range(meta.n_bands)
                )
            )
        return out_s

    if meta.cell_type not in _NUMERIC_CELL_TYPES:
        raise ValueError(f"Unsupported Intrepid CellType {meta.cell_type!r} in {meta.pd_path.name}")

    fmt_ch, _ = _NUMERIC_CELL_TYPES[meta.cell_type]
    arr = array.array(fmt_ch)
    arr.frombytes(raw)
    need_swap = (meta.byte_order == "MSBFirst" and sys.byteorder == "little") or (
        meta.byte_order == "LSBFirst" and sys.byteorder == "big"
    )
    if need_swap:
        arr.byteswap()

    null_v = meta.null_value
    is_float = fmt_ch in ("f", "d")

    def _is_null(v: float | int) -> bool:
        if null_v is None:
            return False
        if is_float:
            if not math.isfinite(v):
                return True
            if abs(float(null_v)) > 1e30:
                return abs(float(v)) >= 0.99 * abs(float(null_v))
            return math.isclose(float(v), float(null_v), rel_tol=1e-6, abs_tol=1e-9)
        return int(v) == int(null_v)

    if meta.n_bands == 1:
        if not null_as_none or null_v is None:
            return arr
        return [None if _is_null(v) else v for v in arr]

    nb = meta.n_bands
    if not null_as_none or null_v is None:
        return [tuple(arr[i * nb : (i + 1) * nb]) for i in range(n_rec)]
    return [tuple(None if _is_null(v) else v for v in arr[i * nb : (i + 1) * nb]) for i in range(n_rec)]


@dataclass
class IntrepidDatabase:
    """Decoded Intrepid Geophysics line or point database."""

    path: Path
    name: str
    data_type: str  # "Line" or "Point"
    version: str
    channels: dict[str, IntrepidChannelMeta]
    line_index: list[IntrepidLineInfo] = field(default_factory=list)
    aliases: dict[str, str] = field(default_factory=dict)  # alias -> channel_name
    n_samples: int = 0

    @property
    def n_lines(self) -> int:
        return len(self.line_index)

    @property
    def channel_names(self) -> list[str]:
        return list(self.channels.keys())

    @property
    def x_channel(self) -> str | None:
        aliased = self.aliases.get("X")
        if aliased and aliased in self.channels:
            return aliased
        return next(
            (c for c in self.channels if c.lower() in ("gda_e", "gda94e", "east", "easting", "x", "longda2020", "longda94", "longitud")),
            None,
        )

    @property
    def y_channel(self) -> str | None:
        aliased = self.aliases.get("Y")
        if aliased and aliased in self.channels:
            return aliased
        return next(
            (c for c in self.channels if c.lower() in ("gda_n", "gda94n", "north", "northing", "y", "latgda2020", "latgda94", "latitude")),
            None,
        )

    @property
    def line_channel(self) -> str | None:
        aliased = self.aliases.get("LineNumber")
        if aliased and aliased in self.channels:
            return aliased
        return next(
            (c for c, m in self.channels.items() if m.is_groupby and "line" in c.lower()),
            None,
        )

    @property
    def crs_info(self) -> dict[str, str]:
        for key in (self.x_channel, self.y_channel, *self.channel_names):
            if key and key in self.channels:
                m = self.channels[key]
                if m.projection or m.datum:
                    return {"projection": m.projection, "datum": m.datum, "units": m.units, "coordinate_type": m.coordinate_type}
        return {}

    def read_channel(
        self,
        name: str,
        *,
        line_index: int | None = None,
        null_as_none: bool = True,
        expand_groupby: bool = False,
    ) -> list[Any] | array.array:
        """Read values for channel ``name`` (optionally restricted to one ``line_index``)."""
        if name not in self.channels:
            raise KeyError(f"Unknown Intrepid channel {name!r}; available: {self.channel_names}")
        meta = self.channels[name]

        if line_index is not None:
            if not (0 <= line_index < len(self.line_index)):
                raise IndexError(f"line_index {line_index} out of range (0..{len(self.line_index) - 1})")
            li = self.line_index[line_index]
            if meta.is_groupby:
                val = _decode_pd_values(meta, start=line_index, count=1, null_as_none=null_as_none)[0]
                return [val] * li.n_samples if expand_groupby else [val]
            return _decode_pd_values(meta, start=li.start_sample, count=li.n_samples, null_as_none=null_as_none)

        vals = _decode_pd_values(meta, null_as_none=null_as_none)
        if meta.is_groupby and expand_groupby and self.line_index:
            expanded: list[Any] = []
            for li in self.line_index:
                v = vals[li.line_index] if li.line_index < len(vals) else None
                expanded.extend([v] * li.n_samples)
            return expanded
        return vals

    def read_line(
        self,
        line_index: int,
        *,
        channels: list[str] | None = None,
        null_as_none: bool = True,
    ) -> dict[str, list[Any] | array.array]:
        """Read a dictionary of channel arrays for a single survey line."""
        names = channels if channels is not None else self.channel_names
        return {
            cname: self.read_channel(cname, line_index=line_index, null_as_none=null_as_none, expand_groupby=True)
            for cname in names
        }

    def iter_rows(
        self,
        *,
        channels: list[str] | None = None,
        limit: int | None = None,
        null_as_none: bool = True,
    ) -> Iterator[dict[str, Any]]:
        """Yield flat sample row dicts across the entire database (broadcasting ``GroupBy`` channels)."""
        names = channels if channels is not None else self.channel_names
        emitted = 0
        if self.line_index:
            for li in self.line_index:
                if limit is not None and emitted >= limit:
                    break
                take = li.n_samples if limit is None else min(li.n_samples, limit - emitted)
                cols: dict[str, Any] = {}
                for cname in names:
                    m = self.channels[cname]
                    if m.is_groupby:
                        v = _decode_pd_values(m, start=li.line_index, count=1, null_as_none=null_as_none)[0]
                        cols[cname] = [v] * take
                    else:
                        cols[cname] = _decode_pd_values(m, start=li.start_sample, count=take, null_as_none=null_as_none)
                for i in range(take):
                    yield {cname: cols[cname][i] for cname in names}
                    emitted += 1
        else:
            take = self.n_samples if limit is None else min(self.n_samples, limit)
            cols = {cname: _decode_pd_values(self.channels[cname], start=0, count=take, null_as_none=null_as_none) for cname in names}
            for i in range(take):
                yield {cname: cols[cname][i] for cname in names}


_NON_INTREPID_DIR_NAMES = frozenset(
    {
        "arc.dir",
        "bnd.dir",
        "cnt.dir",
        "compose.dir",
        "fonts.dir",
        "lab.dir",
        "locale.dir",
        "pal.dir",
        "tic.dir",
    }
)


def _resolve_database_dir(path: str | Path) -> Path:
    p = Path(path)
    if p.is_dir():
        return p
    name_low = p.name.lower()
    if name_low in _NON_INTREPID_DIR_NAMES:
        raise ValueError(f"{p.name} is an ArcInfo/system .dir file, not an Intrepid database marker")
    # Handle <name>..DIR or <name>.DIR marker file (sibling directory, or .DIR inside database dir)
    if name_low.endswith("..dir"):
        cand = p.parent / p.name[:-5]
        if cand.is_dir():
            return cand
        if any(f.suffix.lower() == ".pd" for f in p.parent.iterdir() if f.is_file()):
            return p.parent
    if name_low == ".dir" and any(f.suffix.lower() == ".pd" for f in p.parent.iterdir() if f.is_file()):
        return p.parent
    if p.suffix.lower() == ".dir":
        cand = p.with_suffix("")
        if cand.is_dir():
            return cand
        if any(f.suffix.lower() == ".pd" for f in p.parent.iterdir() if f.is_file()):
            return p.parent
    if p.suffix.lower() == ".isi":
        cand = p.with_suffix("")
        if cand.is_dir():
            return cand
        if any(f.suffix.lower() == ".pd" for f in p.parent.iterdir() if f.is_file()):
            return p.parent
    if p.suffix.lower() in (".pd", ".vec", ".line", ".indx", ".pnt") or name_low == "surveyinfo":
        return p.parent
    raise FileNotFoundError(f"Could not resolve Intrepid database directory from {path}")


def read_pd_file(pd_path: str | Path, tracker: UnseenTracker | None = None) -> tuple[IntrepidChannelMeta, list[Any] | array.array]:
    """Read a standalone Intrepid ``.PD`` channel file (with optional companion ``.PD.vec``)."""
    p = Path(pd_path)
    meta = _read_channel_meta(p, tracker=tracker)
    vals = _decode_pd_values(meta, null_as_none=True)
    return meta, vals


def read_intrepid(path: str | Path, tracker: UnseenTracker | None = None) -> IntrepidDatabase:
    """Open and parse an Intrepid Geophysics database (directory, ``..DIR`` marker, or ``.isi``)."""
    ds_dir = _resolve_database_dir(path)
    pd_files = sorted(p for p in ds_dir.iterdir() if p.is_file() and p.suffix.lower() == ".pd")
    if not pd_files:
        raise ValueError(f"No .PD channel files found in Intrepid directory {ds_dir}")

    # Load optional sibling <db_name>.isi metadata
    isi_meta: dict[str, Any] = {}
    version = ""
    isi_cand = ds_dir.parent / f"{ds_dir.name}.isi"
    if not isi_cand.exists():
        isi_cand = ds_dir / f"{ds_dir.name}.isi"
    if isi_cand.exists():
        parsed_isi = _parse_block_kv(isi_cand.read_text(encoding="latin1", errors="replace"))
        md = parsed_isi.get("MetaData", parsed_isi)
        if isinstance(md, dict):
            version = str(md.get("Version", ""))
            isi_meta = md

    # Load optional SurveyInfo aliases
    aliases: dict[str, str] = {}
    for cand_name in ("SurveyInfo", "surveyinfo"):
        si = ds_dir / cand_name
        if si.exists():
            parsed_si = _parse_block_kv(si.read_text(encoding="latin1", errors="replace"))
            ab = parsed_si.get("Alias", parsed_si)
            if isinstance(ab, dict):
                for k, v in ab.items():
                    if isinstance(v, str):
                        aliases[k] = v
            break

    # First read INDEX.PD if present (Line database)
    idx_pd = next((p for p in pd_files if p.stem.lower() == "index"), None)
    line_index: list[IntrepidLineInfo] = []
    total_samples = 0
    data_type = "Point"

    if idx_pd is not None:
        data_type = "Line"
        idx_meta = _read_channel_meta(idx_pd, tracker=tracker)
        raw_idx = _decode_pd_values(idx_meta, null_as_none=False)
        for li_i, rec in enumerate(raw_idx):
            if isinstance(rec, tuple) and len(rec) >= 4:
                start_s, n_s, aux_f, act_f = int(rec[0]), int(rec[1]), int(rec[2]), int(rec[3])
            elif isinstance(rec, tuple) and len(rec) >= 2:
                start_s, n_s, aux_f, act_f = int(rec[0]), int(rec[1]), 0, 1
            else:
                continue
            line_index.append(IntrepidLineInfo(li_i, start_s, n_s, aux_f, act_f))
        total_samples = sum(li.n_samples for li in line_index)

    # Read all channel metadata
    rev_alias = {v: k for k, v in aliases.items()}
    channels: dict[str, IntrepidChannelMeta] = {}
    for p in pd_files:
        if p.stem.lower() == "index":
            continue
        isi_ch = isi_meta.get(p.stem) if isinstance(isi_meta.get(p.stem), dict) else None
        ch_alias = rev_alias.get(p.stem, "")
        meta = _read_channel_meta(
            p,
            isi_channel=isi_ch,
            alias=ch_alias,
            n_lines_db=len(line_index),
            total_samples_db=total_samples,
            tracker=tracker,
        )
        channels[meta.name] = meta
        if meta.alias and meta.alias not in aliases:
            aliases[meta.alias] = meta.name

    if not line_index and channels:
        total_samples = max(m.n_records for m in channels.values())

    # Populate line_id on IntrepidLineInfo from the GroupBy line-number channel if present
    line_ch_name = aliases.get("LineNumber") or next(
        (c for c, m in channels.items() if m.is_groupby and "line" in c.lower()),
        None,
    )
    if line_index and line_ch_name and line_ch_name in channels and channels[line_ch_name].is_groupby:
        lvals = _decode_pd_values(channels[line_ch_name], null_as_none=True)
        line_index = [
            IntrepidLineInfo(
                li.line_index,
                li.start_sample,
                li.n_samples,
                li.aux_flag,
                li.active_flag,
                line_id=lvals[li.line_index] if li.line_index < len(lvals) else None,
            )
            for li in line_index
        ]

    if tracker is not None:
        tracker.count_database(samples=total_samples)

    return IntrepidDatabase(
        path=ds_dir,
        name=ds_dir.name,
        data_type=data_type,
        version=version,
        channels=channels,
        line_index=line_index,
        aliases=aliases,
        n_samples=total_samples,
    )


open_intrepid = read_intrepid
