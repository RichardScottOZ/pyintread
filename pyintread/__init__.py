"""Clean-room, read-only pure-Python reader for Intrepid Geophysics databases.

Reads Intrepid ``Line`` and ``Point`` geophysical databases (``..DIR``, ``.PD``,
``.PD.vec``, ``.isi``, ``INDEX.PD``, ``SurveyInfo``) with zero mandatory dependencies.
"""

from __future__ import annotations

from ._tracker import UnseenTracker
from .exporters import export_csv, export_geoh5, export_geojson, export_parquet
from .reader import (
    DEFAULT_PD_HEADER_SIZE,
    IntrepidChannelMeta,
    IntrepidDatabase,
    IntrepidLineInfo,
    open_intrepid,
    read_intrepid,
    read_pd_file,
)

__version__ = "0.1.0"
__all__ = [
    "__version__",
    "DEFAULT_PD_HEADER_SIZE",
    "IntrepidChannelMeta",
    "IntrepidDatabase",
    "IntrepidLineInfo",
    "UnseenTracker",
    "export_csv",
    "export_geoh5",
    "export_geojson",
    "export_parquet",
    "open_intrepid",
    "read_intrepid",
    "read_pd_file",
]
