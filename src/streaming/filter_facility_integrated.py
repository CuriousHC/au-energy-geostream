"""Utility script to prune facility_integrated.csv to operating units only."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Set

import pandas as pd

OPERATING_FACILITIES_CSV = Path("data/streaming/integrated/facilities_operating_final.csv")
FACILITY_INTEGRATED_CSV = Path("data/streaming/integrated/facility_integrated.csv")


def load_valid_unit_codes(operating_csv: Path) -> Set[str]:
    """Return the set of unit codes that remain in the operating-facilities export."""
    df = pd.read_csv(operating_csv)
    return set(df["unit_code"].dropna().astype(str))


def filter_integrated_rows(
    integrated_csv: Path,
    valid_unit_codes: Set[str],
) -> pd.DataFrame:
    """Drop rows whose unit_code is not present in the allowed set."""
    integrated_df = pd.read_csv(integrated_csv)
    filtered_df = integrated_df[integrated_df["unit_code"].astype(str).isin(valid_unit_codes)].copy()
    return filtered_df


def main() -> int:
    if not OPERATING_FACILITIES_CSV.exists():
        print(f"[ERROR] Missing operating facilities CSV at {OPERATING_FACILITIES_CSV}")
        return 1
    if not FACILITY_INTEGRATED_CSV.exists():
        print(f"[ERROR] Missing facility integrated CSV at {FACILITY_INTEGRATED_CSV}")
        return 1

    valid_unit_codes = load_valid_unit_codes(OPERATING_FACILITIES_CSV)
    filtered_df = filter_integrated_rows(FACILITY_INTEGRATED_CSV, valid_unit_codes)
    filtered_df.to_csv(FACILITY_INTEGRATED_CSV, index=False)
    print(
        f"[INFO] Filtered facility_integrated.csv to {len(filtered_df)} rows "
        f"using {len(valid_unit_codes)} operating unit codes."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
