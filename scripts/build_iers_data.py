#!/usr/bin/env python3
"""Rebuild the pinned Earth-rotation/leap-second archive from USNO finals2000A.all.

Usage: python scripts/build_iers_data.py /path/to/finals2000A.all
"""
from __future__ import annotations

from hashlib import sha256
import io
from pathlib import Path
import sys
import zipfile

import numpy as np
from skyfield import timelib
from skyfield.data import iers


DESTINATION = Path(__file__).resolve().parents[1] / "astrology" / "jpl" / "data" / "iers.npz"
FIXED_ZIP_TIME = (1980, 1, 1, 0, 0, 0)


def build_iers_archive(source_path: Path, destination: Path = DESTINATION) -> dict:
    source_bytes = source_path.read_bytes()
    source_sha256 = sha256(source_bytes).hexdigest()
    with io.BytesIO(source_bytes) as stream:
        utc_mjd, dut1 = iers.parse_dut1_from_finals_all(stream)
    daily_tt, daily_delta_t, leap_dates, leap_offsets = iers.build_timescale_arrays(
        utc_mjd, dut1
    )
    arrays = {
        "tt_jd_minus_arange": daily_tt - np.arange(len(daily_tt)),
        "delta_t_1e7": (daily_delta_t * 1e7).round(),
        "leap_dates": leap_dates,
        "leap_offsets": leap_offsets,
    }

    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(
        destination, mode="w", compression=zipfile.ZIP_DEFLATED, compresslevel=9
    ) as archive:
        for name, value in arrays.items():
            buffer = io.BytesIO()
            np.save(buffer, np.asanyarray(value), allow_pickle=False)
            info = zipfile.ZipInfo(f"{name}.npy", date_time=FIXED_ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, buffer.getvalue())

    output_bytes = destination.read_bytes()
    output_sha256 = sha256(output_bytes).hexdigest()
    ts = timelib.Timescale((daily_tt, daily_delta_t), leap_dates, leap_offsets)
    last_date = ts.tt_jd(float(ts.delta_t_table[0][-1])).tt_strftime("%Y-%m-%d")
    return {
        "source_sha256": source_sha256,
        "output_sha256": output_sha256,
        "output_bytes": len(output_bytes),
        "last_date": last_date,
        "leap_count": int(len(leap_dates)),
        "last_leap_offset": float(leap_offsets[-1]),
    }


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        raise SystemExit(__doc__)
    summary = build_iers_archive(Path(argv[1]))
    print(
        f"wrote {DESTINATION.name} ({summary['output_bytes']} bytes), "
        f"last_date={summary['last_date']}, "
        f"source_sha256={summary['source_sha256']}, "
        f"iers_sha256={summary['output_sha256']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
