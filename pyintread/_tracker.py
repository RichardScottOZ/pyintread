"""Privacy-safe structural anomaly tracker for pyintread.

Records only anonymous counts, data-type labels, and structural remainder totals —
never filenames, paths, channel names, line numbers, coordinates, or survey values.
"""

from __future__ import annotations

from collections import Counter


class UnseenTracker:
    """Accumulates anonymous Intrepid database statistics and structural anomalies."""

    def __init__(self) -> None:
        self.db_count: int = 0
        self.channel_counts: Counter[str] = Counter()
        self.events: Counter[tuple[str, str]] = Counter()
        self.total_remainder_bytes: int = 0
        self.total_samples: int = 0

    def count_database(self, *, samples: int = 0) -> None:
        self.db_count += 1
        self.total_samples += samples

    def count_channel(self, cell_type: str, *, remainder_bytes: int = 0) -> None:
        self.channel_counts[cell_type] += 1
        self.total_remainder_bytes += remainder_bytes

    def record(self, category: str, detail: str) -> None:
        self.events[(category, detail)] += 1

    @property
    def total_channels(self) -> int:
        return sum(self.channel_counts.values())

    @property
    def total_events(self) -> int:
        return sum(self.events.values())

    def format_report(self) -> str:
        lines = [
            "=== pyintread Privacy-Safe Structural Scan Report ===",
            f"Databases scanned : {self.db_count}",
            f"Channels verified : {self.total_channels}",
            f"By cell type      : {dict(sorted(self.channel_counts.items()))}",
            f"Total samples     : {self.total_samples:,}",
            f"EOF remainder     : {self.total_remainder_bytes} B",
        ]
        if self.total_events == 0 and self.total_remainder_bytes == 0:
            lines.append("Status            : CLEAN (0 unseen events, 0 B remainder)")
        else:
            lines.append(f"Status            : {self.total_events} unseen event(s)")
            for (cat, det), cnt in sorted(self.events.items()):
                lines.append(f"  - {cat}: {det} (x{cnt})")
        return "\n".join(lines)
