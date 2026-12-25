#!/usr/bin/env python3
"""Reproducible public government sample fetcher for pyintread (gitignored under intrepid_samples/).

Uses HTTP Range requests to surgically extract public Intrepid Geophysics
databases and paired ASEG-GDF2 ASCII witnesses from South Australia SARIG ZIPs.
"""

from __future__ import annotations

import argparse
import io
import urllib.request
import zipfile
from pathlib import Path

HEADERS = {"User-Agent": "Mozilla/5.0 (pyintread public-archive research)"}


class RemoteRangeFile(io.RawIOBase):
    """Seekable read-only file backed by HTTP Range requests."""

    def __init__(self, url: str, timeout: int = 30) -> None:
        self.url = url
        self.timeout = timeout
        self.pos = 0
        req = urllib.request.Request(url, method="HEAD", headers=HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                self.size = int(resp.headers.get("Content-Length", "0"))
        except Exception:
            req2 = urllib.request.Request(url, headers={**HEADERS, "Range": "bytes=0-0"})
            with urllib.request.urlopen(req2, timeout=timeout) as resp:
                cr = resp.headers.get("Content-Range", "")
                self.size = int(cr.split("/")[-1]) if "/" in cr else int(resp.headers.get("Content-Length", "0"))
        if self.size <= 0:
            raise RuntimeError(f"Could not determine remote file size for {url}")
        self._buf_start = -1
        self._buf = b""

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self.pos

    def seek(self, offset: int, whence: int = io.SEEK_SET) -> int:
        if whence == io.SEEK_SET:
            self.pos = offset
        elif whence == io.SEEK_CUR:
            self.pos += offset
        elif whence == io.SEEK_END:
            self.pos = self.size + offset
        return self.pos

    def read(self, n: int = -1) -> bytes:
        if n is None or n < 0:
            n = self.size - self.pos
        if n <= 0 or self.pos >= self.size:
            return b""
        end = min(self.pos + n, self.size)
        if self._buf_start >= 0 and self._buf_start <= self.pos and end <= self._buf_start + len(self._buf):
            rel = self.pos - self._buf_start
            out = self._buf[rel : rel + (end - self.pos)]
            self.pos = end
            return out
        fetch_end = min(max(end, self.pos + 65536), self.size)
        req = urllib.request.Request(self.url, headers={**HEADERS, "Range": f"bytes={self.pos}-{fetch_end - 1}"})
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = resp.read()
        self._buf_start = self.pos
        self._buf = data
        take = end - self.pos
        self.pos = end
        return data[:take]

    def readinto(self, b: bytearray | memoryview) -> int:  # type: ignore[override]
        data = self.read(len(b))
        n = len(data)
        b[:n] = data
        return n


def fetch_zip_intrepid(out_dir: Path, tag: str, url: str, *, max_total_mb: float = 26.0) -> None:
    print(f"\n=== [{tag}] ===")
    try:
        rf = RemoteRangeFile(url, timeout=30)
        with zipfile.ZipFile(rf, "r") as zf:
            infos = [
                i
                for i in zf.infolist()
                if not i.is_dir()
                and any(
                    i.filename.lower().endswith(e)
                    for e in (".pd", ".vec", ".isi", "..line", "..indx", "..dir", "surveyinfo", ".dfn", ".dat")
                )
                and i.file_size < 20 * 1024 * 1024
            ]
            infos.sort(key=lambda i: (i.filename.lower().endswith(".dat"), i.file_size))
            tot = 0
            count = 0
            for info in infos:
                if tot + info.file_size > max_total_mb * 1024 * 1024:
                    continue
                dest = out_dir / tag / info.filename.lstrip("/\\")
                dest.parent.mkdir(parents=True, exist_ok=True)
                if not dest.exists() or dest.stat().st_size != info.file_size:
                    dest.write_bytes(zf.read(info))
                tot += info.file_size
                count += 1
            print(f"  [OK] {count} files ({tot / 1e6:.2f} MB)")
    except Exception as exc:
        print(f"  [WARN] {type(exc).__name__}: {exc}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch public SA SARIG Intrepid Geophysics database samples.")
    parser.add_argument("--out", type=Path, default=Path("intrepid_samples"), help="Output directory (gitignored)")
    args = parser.parse_args()
    out = args.out
    out.mkdir(parents=True, exist_ok=True)

    fetch_zip_intrepid(
        out,
        "sa_2013sa035",
        "https://demstedpprodaue12.blob.core.windows.net/mesac-public/resources/files/6211010/2013SA035%20-%20Endeavour%2020%20Lines.ZIP",
    )
    fetch_zip_intrepid(
        out,
        "sa_2013sa037",
        "https://demstedpprodaue12.blob.core.windows.net/mesac-public/resources/files/6213234/2013SA037%20-%20Robins%20Rise.ZIP",
    )
    fetch_zip_intrepid(
        out,
        "sa_2007sa270_aeem",
        "https://demstedpprodaue12.blob.core.windows.net/mesac-public/resources/files/6000375/2007SA270_EL03714_AEEM.zip",
    )
    fetch_zip_intrepid(
        out,
        "sa_grav",
        "https://demstedpprodaue12.blob.core.windows.net/mesac-public/resources/files/5953036/2006SA014_EL3271_etc_AEGravMag.zip",
    )


if __name__ == "__main__":
    main()
