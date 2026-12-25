"""Integration tests against real public SA SARIG Intrepid Geophysics databases.

Skipped automatically when ``intrepid_samples/`` has not been fetched locally.
Run ``python fetch_intrepid_samples.py`` to populate the corpus.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from pyintread import read_intrepid
from pyintread.unseen import scan_path

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "intrepid_samples"

pytestmark = pytest.mark.skipif(
    not SAMPLES_DIR.exists() or not any(SAMPLES_DIR.rglob("*.PD")),
    reason="Local public Intrepid sample corpus not present (run fetch_intrepid_samples.py)",
)


def _find_db(name: str) -> Path:
    hits = [p for p in SAMPLES_DIR.rglob(name) if p.is_dir()]
    assert hits, f"Expected sample database {name} under {SAMPLES_DIR}"
    return hits[0]


def test_full_corpus_zero_remainder_and_zero_unseen() -> None:
    trk = scan_path(SAMPLES_DIR)
    assert trk.db_count >= 5
    assert trk.total_channels >= 70
    assert trk.total_samples >= 2_893_000
    assert trk.total_events == 0
    assert trk.total_remainder_bytes == 0


def test_2013sa035_exact_aseg_gdf2_witness() -> None:
    ds_dir = _find_db("2013SA035_GPMag_DS")
    dat_hits = list(SAMPLES_DIR.rglob("2013SA035_GPMag_ASCII.dat"))
    assert dat_hits, "Paired ASEG-GDF2 witness 2013SA035_GPMag_ASCII.dat not found"

    db = read_intrepid(ds_dir)
    assert db.n_lines == 20
    assert db.n_samples == 21_606
    assert db.x_channel == "LONGDA2020"
    assert db.y_channel == "LATGDA2020"
    assert db.line_channel == "LINE"

    # Fixed-width column spans from paired 2013SA035_GPMag_ASCII.ddf / .dfn:
    # Project(1-16), Operator(17-33), Area(34-50), LINE(51-56), GDA_E(57-68),
    # GDA_N(69-80), TMI(81-90), LATGDA2020(91-107), LATGDA94(108-124),
    # LONGDA2020(125-141), LONGDA94(142-158), X_LCCSA_2020(159-175), Y_LCCSA_2020(176-192)
    witness_by_line: dict[int, list[tuple[str, str, str, float, float, float, float, float, float, float, float, float]]] = {}
    for ln in dat_hits[0].read_text(encoding="latin1").splitlines():
        if len(ln) < 190:
            continue
        proj = ln[0:16].strip()
        oper = ln[16:33].strip()
        area = ln[33:50].strip()
        line_num = int(round(float(ln[50:56])))
        nums = (
            float(ln[56:68]),
            float(ln[68:80]),
            float(ln[80:90]),
            float(ln[90:107]),
            float(ln[107:124]),
            float(ln[124:141]),
            float(ln[141:158]),
            float(ln[158:175]),
            float(ln[175:192]),
        )
        witness_by_line.setdefault(line_num, []).append((proj, oper, area, *nums))

    checked_rows = 0
    max_num_err = 0.0
    str_mismatches = 0
    for li in db.line_index:
        lid = int(round(float(li.line_id)))
        w_rows = witness_by_line[lid]
        assert len(w_rows) == li.n_samples
        ldata = db.read_line(li.line_index)
        for i, wr in enumerate(w_rows):
            if (ldata["Project"][i] != wr[0]) or (ldata["Operator"][i] != wr[1]) or (ldata["Area"][i] != wr[2]):
                str_mismatches += 1
            num_pairs = (
                (ldata["GDA_E"][i], wr[3]),
                (ldata["GDA_N"][i], wr[4]),
                (ldata["TMI"][i], wr[5]),
                (ldata["LATGDA2020"][i], wr[6]),
                (ldata["LATGDA94"][i], wr[7]),
                (ldata["LONGDA2020"][i], wr[8]),
                (ldata["LONGDA94"][i], wr[9]),
                (ldata["X_LCCSA_2020"][i], wr[10]),
                (ldata["Y_LCCSA_2020"][i], wr[11]),
            )
            for a, b in num_pairs:
                err = abs(float(a) - b)
                if err > max_num_err:
                    max_num_err = err
            checked_rows += 1

    assert checked_rows == 21_606
    assert str_mismatches == 0
    assert max_num_err <= 0.0051  # 2-decimal ASCII rounding limit


def test_2013sa037_2007sa270_and_2006sa014_databases() -> None:
    db_037 = read_intrepid(_find_db("2013SA037_GPMag_DS"))
    assert db_037.n_lines == 54
    assert db_037.n_samples == 7_369
    assert db_037.channels["ddmmyy"].cell_type == "Signed32BitInteger"
    assert db_037.channels["EL"].cell_type == "Character"

    db_aem = read_intrepid(_find_db("2007SA270_AEEM_DS"))
    assert db_aem.n_lines == 81
    assert db_aem.n_samples == 805_368
    assert db_aem.channels["LINE"].is_groupby is True
    assert db_aem.channels["LINE"].cell_type == "Signed32BitInteger"
    assert db_aem.x_channel == "East"  # Gracefully falls back when aliased channel is absent

    db_b1 = read_intrepid(_find_db("2006SA014_BLOCK1_MAG_DS"))
    assert db_b1.n_lines == 292
    assert db_b1.n_samples == 1_979_458
    assert db_b1.channels["rt"].cell_type == "String"

    db_b2 = read_intrepid(_find_db("2006SA014_BLOCK2_MAG_DS"))
    assert db_b2.n_lines == 39
    assert db_b2.n_samples == 79_403
    assert len(db_b2.channels) == 30
    assert db_b2.channels["rt"].cell_type == "String"
    assert set(db_b2.read_channel("rt")[:100])  # Non-empty strings decoded
