"""Open-format exporters (CSV, Parquet, GeoJSON, GeoH5) for Intrepid Geophysics databases."""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path
from typing import Any

from .reader import IntrepidDatabase


def export_csv(
    db: IntrepidDatabase,
    path: str | Path,
    *,
    channels: list[str] | None = None,
    limit: int | None = None,
) -> Path:
    """Export an ``IntrepidDatabase`` to CSV (zero third-party dependencies)."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    names = channels if channels is not None else db.channel_names
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(names)
        for row in db.iter_rows(channels=names, limit=limit, null_as_none=True):
            w.writerow(["" if row[c] is None else row[c] for c in names])
    return out


def export_parquet(
    db: IntrepidDatabase,
    path: str | Path,
    *,
    channels: list[str] | None = None,
    limit: int | None = None,
) -> Path:
    """Export an ``IntrepidDatabase`` column-by-column to Apache Parquet (requires ``pyarrow``)."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    names = channels if channels is not None else db.channel_names
    columns: dict[str, Any] = {}
    for cname in names:
        vals = db.read_channel(cname, null_as_none=True, expand_groupby=True)
        if limit is not None:
            vals = vals[:limit]
        columns[cname] = list(vals) if not isinstance(vals, list) else vals
    pq.write_table(pa.table(columns), str(out))
    return out


def export_geojson(
    db: IntrepidDatabase,
    path: str | Path,
    *,
    x_channel: str | None = None,
    y_channel: str | None = None,
    decimate: int = 1,
) -> Path:
    """Export survey flight lines (``LineString``) or points (``Point``) to GeoJSON (zero dependencies)."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    xc = x_channel or db.x_channel
    yc = y_channel or db.y_channel
    if not xc or not yc:
        raise ValueError(f"Could not determine X/Y channels in {db.name}; pass x_channel and y_channel explicitly")
    step = max(1, int(decimate))
    features: list[dict[str, Any]] = []

    if db.line_index:
        for li in db.line_index:
            xs = db.read_channel(xc, line_index=li.line_index, null_as_none=True)
            ys = db.read_channel(yc, line_index=li.line_index, null_as_none=True)
            coords = [
                [float(xs[i]), float(ys[i])]
                for i in range(0, len(xs), step)
                if xs[i] is not None and ys[i] is not None and math.isfinite(xs[i]) and math.isfinite(ys[i])
            ]
            if len(coords) >= 2:
                features.append(
                    {
                        "type": "Feature",
                        "properties": {
                            "line_index": li.line_index,
                            "line_id": li.line_id,
                            "n_samples": li.n_samples,
                        },
                        "geometry": {"type": "LineString", "coordinates": coords},
                    }
                )
    else:
        xs = db.read_channel(xc, null_as_none=True)
        ys = db.read_channel(yc, null_as_none=True)
        for i in range(0, min(len(xs), len(ys)), step):
            if xs[i] is not None and ys[i] is not None and math.isfinite(xs[i]) and math.isfinite(ys[i]):
                features.append(
                    {
                        "type": "Feature",
                        "properties": {"index": i},
                        "geometry": {"type": "Point", "coordinates": [float(xs[i]), float(ys[i])]},
                    }
                )

    fc = {"type": "FeatureCollection", "name": db.name, "features": features}
    out.write_text(json.dumps(fc, indent=2), encoding="utf-8")
    return out


def export_geoh5(
    db: IntrepidDatabase,
    path: str | Path,
    *,
    x_channel: str | None = None,
    y_channel: str | None = None,
    z_channel: str | None = None,
    channels: list[str] | None = None,
    limit: int | None = None,
) -> Path:
    """Export an ``IntrepidDatabase`` to Geoscience ANALYST ``Points`` (``.geoh5``)."""
    import numpy as np
    from geoh5py.objects import Points
    from geoh5py.workspace import Workspace

    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    xc = x_channel or db.x_channel
    yc = y_channel or db.y_channel
    if not xc or not yc:
        raise ValueError(f"Could not determine X/Y channels in {db.name}")

    xs = np.asarray(db.read_channel(xc, null_as_none=False)[:limit], dtype=np.float64)
    ys = np.asarray(db.read_channel(yc, null_as_none=False)[:limit], dtype=np.float64)
    if z_channel and z_channel in db.channels:
        zs = np.asarray(db.read_channel(z_channel, null_as_none=False)[:limit], dtype=np.float64)
    else:
        zs = np.zeros_like(xs)

    verts = np.column_stack([xs, ys, zs])
    want = channels if channels is not None else [c for c in db.channel_names if c not in (xc, yc, z_channel)]
    with Workspace.create(str(out)) as ws:
        obj = Points.create(ws, name=db.name, vertices=verts)
        for cname in want:
            m = db.channels[cname]
            if m.n_bands != 1 or m.cell_type in ("Character", "String"):
                continue
            raw_vals = db.read_channel(cname, null_as_none=False, expand_groupby=True)[: len(verts)]
            arr = np.asarray(raw_vals, dtype=np.float32)
            if m.null_value is not None and abs(float(m.null_value)) > 1e30:
                arr[np.abs(arr) >= 1e30] = np.nan
            obj.add_data({cname: {"values": arr}})
    return out
