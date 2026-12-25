# Public Sample Corpus Provenance

Every validation check and showcase figure in `pyintread` is derived strictly from publicly released statutory government geophysical surveys (South Australia SARIG / GSSA). No survey data is committed to this repository; `fetch_intrepid_samples.py` reproduces the local `intrepid_samples/` corpus directly from official government portals.

| Tag | Jurisdiction & Portal | Survey / Package | Intrepid Databases Verified | Paired Open-Format Witnesses |
| :--- | :--- | :--- | :--- | :--- |
| `sa_2013sa035` | South Australia — SARIG / GSSA | `2013SA035` Endeavour Ground Magnetics | `2013SA035_GPMag_DS` (20 lines, 21,606 samples, 13 channels: `IEEE8ByteReal`, `GroupBy` `LINE`, `Character` `Project`/`Operator`/`Area`) | `2013SA035_GPMag_ASCII.dat` + `.dfn` (**21,606 / 21,606 rows × 12 channels**, `0` string mismatches, exact numeric match to ASCII rounding) |
| `sa_2013sa037` | South Australia — SARIG / GSSA | `2013SA037` Robins Rise Ground Magnetics | `2013SA037_GPMag_DS` (54 lines, 7,369 samples, 19 channels: `Signed32BitInteger`, `IEEE8ByteReal`, `Character`) | `2013SA037_GPMag_ASCII.dat` + `.dfn` (`0 B` EOF remainder on 20/20 `.PD` files) |
| `sa_2007sa270_aeem` | South Australia — SARIG / GSSA | `2007SA270` EL03714 Airborne EM | `2007SA270_AEEM_DS` (81 lines, 805,368 samples: `Conductivity`, `Depth`, `Distance`, `East`, `Signed32BitInteger` `GroupBy` `LINE`) | `0 B` EOF remainder across all 805,368 samples |
| `sa_grav` | South Australia — SARIG / GSSA | `2006SA014` EL3271 Airborne Grav/Mag | `2006SA014_BLOCK1_MAG_DS` (292 lines, 1,979,458 samples) & `2006SA014_BLOCK2_MAG_DS` (39 lines, 79,403 samples, 30 channels incl. `String` `rt.PD`) | `0 B` EOF remainder across 2,058,861 samples |
