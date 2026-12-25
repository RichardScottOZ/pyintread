# Intrepid Geophysics Database Format Notes (Clean-Room)

All structural specifications below were derived strictly by inspecting publicly archived statutory government geophysical surveys (South Australia SARIG / GSSA) and cross-validating against companion ASEG-GDF2 (`.dat`/`.dfn`) exports.

---

## 1. Directory & Companion File Layout

An Intrepid Geophysics vector database (`Line` or `Point`) is stored as a directory `<DB_NAME>/` (typically paired with a 0-byte `<DB_NAME>..DIR` marker and `<DB_NAME>.isi` metadata file in the parent directory):

| File Pattern | Format | Role |
| :--- | :--- | :--- |
| `<DB_NAME>..DIR` | 0-byte marker | Sibling marker identifying `<DB_NAME>/` as an Intrepid dataset directory |
| `<DB_NAME>.isi` | Nested ASCII (`MetaData Begin ... End`) | Channel schema (`GroupBy`, `DataType`, `DataLength` in bits, `ByteOrder`, `Alias`, `Projection`, `Datum`, `DisplayNullAs`) |
| `SurveyInfo` | Nested ASCII (`Alias Begin ... End`) | Canonical role aliases (`X`, `Y`, `LineNumber`, `FlightNumber`, `DateCode`) |
| `INDEX.PD` + `INDEX.vec` | 512 B header + `n_lines × 16 B` (`4 × int32`) | Line index table for `Line` databases: `(start_sample, n_samples, aux_flag, active_flag)` per line |
| `<Channel>.PD` | 512 B binary header + raw packed channel records | Binary channel payload (one file per channel, columnar layout) |
| `<Channel>.PD.vec` | Nested ASCII (`DatasetHeader Begin ... End`) | Channel header (`DataType`, `ByteOrder`, `CellType`, `NullCellValue`, `NrOfLines`, `NrOfCellsPerLine`, `NrOfBands`, `CoordinateSpace`, `FormatInfo`) |
| `<Channel>..LINE` / `INDEX..INDX` | Small ASCII marker | Intrepid field-creation annotation |

---

## 2. Binary `.PD` File Layout (512-Byte Fixed Header + Packed Payload)

Every `.PD` file begins with a fixed **512-byte (`0x200`) binary header** (in the file's declared `ByteOrder`: `LSBFirst` little-endian `<` or `MSBFirst` big-endian `>`), followed immediately by packed channel data running to EOF (`0 B` remainder):

| Offset | Type | Field | Verified Semantics |
| :--- | :--- | :--- | :--- |
| `0x040` | `H` | `n_cells_16` | 16-bit `NrOfCellsPerLine` (see 32-bit value at `0x1B2`) |
| `0x042` | `H` | `n_lines_16` | 16-bit `NrOfLines` (see 32-bit value at `0x1B6`) |
| `0x044` | `H` | `n_bands_16` | 16-bit `NrOfBands` (see 32-bit value at `0x1BA`) |
| `0x090` | `H` | `version_code` | Format version code (`1000` / `1002`) |
| `0x092` | `H` | `type_code` | Binary cell type tag (`1` = `float32`, `2` = integer, `3` = `float64`, `6` = `Character`/`String`) |
| `0x09C` | `H` | `storage_class` | `1` = direct / `GroupBy` (1 value per line), `2` = indexed per-sample |
| `0x09E` | `H` | `header_size` | Header byte length (`512` = `0x0200`) |
| `0x0AE` | `2s` | `magic_ok` | `0x4F4B` (`"OK"` / `"KO"`) |
| `0x0B2` | `2s` | `magic_p1` | `0x5031` (`"P1"` / `"1P"`) |
| `0x0B4` | `H` | `bit_width` | Exact **bits per band element** (`32` = 4 B, `64` = 8 B; for `Character`/`String` channels, exact fixed string width in bits, e.g. `24` = 3 B, `48` = 6 B, `72` = 9 B, `96` = 12 B) |
| `0x0B6` | `H` | `storage_mode` | `1` = direct / per-line (`GroupBy`), `2` = indexed variable-length lines via `INDEX.PD` |
| `0x156` | `24s` | `index_name` | Space-padded ASCII name of the index field (e.g. `"INDEX                   "`) for indexed channels |
| `0x1B2` | `I` | `n_cells_per_line` | 32-bit max samples per line (or total points for `Point` datasets) |
| `0x1B6` | `I` | `n_lines` | 32-bit line count |
| `0x1BA` | `I` | `n_bands` | 32-bit band count (`1` for scalar, `4` for `INDEX.PD`, `N` for multi-band vectors) |
| `0x1C4` | `I` | `format_epoch` | `21121993` (21 Dec 1993 Intrepid format signature) |

### Payload (`header_size .. EOF`, Exact `0 B` Remainder)
- **Element stride:** `rec_stride = (bit_width // 8) * n_bands`.
- **Multi-band layout:** Band-interleaved per record (`(n_records, n_bands)`), verified on `INDEX.PD` (`n_bands = 4`, `4 × int32` per line).
- **Per-line (`GroupBy`) vs Per-sample:**
  - `GroupBy` channels (`storage_mode == 1`, `NrOfCellsPerLine == 1`, `GroupBy = yes` in `.isi`) hold **1 record per line** (`n_records == n_lines`).
  - Per-sample channels (`storage_mode == 2`) hold `sum(INDEX.n_samples)` contiguous records across all lines; line `k` spans slice `[start_sample : start_sample + n_samples]`.
- **String channels (`Character` / `String`):** Fixed-width `bit_width // 8`-byte Latin-1 strings (NUL/space-padded; no length prefix).
- **Null values:** Declared per channel in `.PD.vec` (`NullCellValue`, e.g. `-5.0E+75` for `IEEE8ByteReal`, `-2147483648` for `Signed32BitInteger`).
