# Pinned Earth-rotation and leap-second table

`iers.npz` stores the compressed daily `TT - UT1` (Delta T) and leap-second
tables generated from USNO's official IERS Bulletin A / Rapid Service file
[`finals2000A.all`](https://maia.usno.navy.mil/ser7/finals2000A.all)
(retrieved `2026-12-20`, `Last-Modified: Thu, 17 Dec 2026 17:39:21 GMT`).

- Source `finals2000A.all` SHA-256:
  `d5d82c50f00c07768116e124da0863c663d2eaaad82661a6950be1f19396d92c`
- Generated `iers.npz` SHA-256:
  `6b69a4eb327ccc82892a370d4b579de9a9714af6c1fd0e5bcad5d205b7437b4f`
- Earth-rotation table end date: `2027-12-24` (includes predictions; future leap
  seconds remain uncertain; verified no new leap second in `tai-utc.dat`
  beyond `2017-01-01` offset `37.0 s`).

To rebuild from a newly downloaded official `finals2000A.all`, run:

```sh
python scripts/build_iers_data.py /path/to/finals2000A.all
```

Then update `IERS_SHA256` in `astrology/jpl/time_scales.py` and re-run
`python scripts/check_ephemeris_release.py` and the release tests. No network
access occurs at application runtime.
