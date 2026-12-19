"""Data-quality checks and cleaning, with a report of everything found and done.

Every dataset goes through `check_table` (for tables) or `check_grid` (for map layers) before
it is used. Each check either passes, or records how many rows or cells failed and what was
done about them. Nothing is dropped or changed silently: the report lists every action.

The rules are plain dictionaries so the organisers' datasets can be given their own rules
without new code.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


@dataclass
class Report:
    name: str
    rows_in: int = 0
    rows_out: int = 0
    findings: list = field(default_factory=list)       # dicts: check, column, failed, action

    def add(self, check: str, column: str, failed: int, action: str) -> None:
        self.findings.append({"check": check, "column": column, "failed": int(failed), "action": action})

    @property
    def problems(self) -> int:
        return sum(f["failed"] for f in self.findings)

    def to_dict(self) -> dict:
        return {"dataset": self.name, "rows_in": self.rows_in, "rows_out": self.rows_out,
                "rows_removed": self.rows_in - self.rows_out, "problems_found": self.problems,
                "findings": self.findings}

    def to_markdown(self) -> str:
        lines = [f"### {self.name}", "",
                 f"Rows in: {self.rows_in:,}. Rows out: {self.rows_out:,}. "
                 f"Problems found: {self.problems:,}.", ""]
        if not self.findings:
            return "\n".join(lines + ["All checks passed.", ""])
        lines += ["| Check | Column | Failed | Action |", "|---|---|---|---|"]
        lines += [f"| {f['check']} | {f['column']} | {f['failed']:,} | {f['action']} |" for f in self.findings]
        return "\n".join(lines + [""])


def check_table(df: pd.DataFrame, name: str, *, required=(), ranges=None, allowed=None, key=None, time_col=None,
                expect_step=None, fill=None, spike=None) -> tuple[pd.DataFrame, Report]:
    """Clean a table and report what was found.

    required     columns that must exist
    ranges       {column: (low, high)}; values outside are set to missing
    allowed      {column: set of permitted values}; other rows are dropped
    key          columns that identify a row; exact repeats are dropped
    time_col     column to parse as time, sort by, and check for gaps
    expect_step  expected spacing of time_col (a pandas offset string such as "1h")
    fill         {column: "interpolate" | "zero" | "drop"}: what to do with missing values
    spike        {column: largest believable jump between neighbouring rows}; larger jumps set to missing
    """
    rep = Report(name, rows_in=len(df))
    df = df.copy()
    missing_cols = [c for c in required if c not in df.columns]
    if missing_cols:
        raise ValueError(f"{name}: required columns missing: {missing_cols}")

    for col in (ranges or {}):                              # numbers stored as text become numbers or missing
        before = df[col].isna().sum()
        df[col] = pd.to_numeric(df[col], errors="coerce")
        bad = int(df[col].isna().sum() - before)
        if bad:
            rep.add("not a number", col, bad, "set to missing")

    if time_col:
        parsed = pd.to_datetime(df[time_col], errors="coerce")
        bad = int(parsed.isna().sum())
        if bad:
            rep.add("unreadable time", time_col, bad, "row dropped")
        df[time_col] = parsed
        df = df[parsed.notna()]

    if key:
        dup = int(df.duplicated(subset=list(key)).sum())
        if dup:
            rep.add("duplicate row", "+".join(key), dup, "kept the first")
            df = df.drop_duplicates(subset=list(key))

    for col, (lo, hi) in (ranges or {}).items():
        bad = (df[col] < lo) | (df[col] > hi)
        if bad.any():
            rep.add(f"outside {lo} to {hi}", col, int(bad.sum()), "set to missing")
            df.loc[bad, col] = np.nan

    for col, values in (allowed or {}).items():
        bad = ~df[col].isin(values)
        if bad.any():
            rep.add("value not permitted", col, int(bad.sum()), "row dropped")
            df = df[~bad]

    if time_col:
        df = df.sort_values(time_col)
        if expect_step:
            gaps = df[time_col].diff().dropna()
            step = pd.Timedelta(expect_step)
            # A long break is a boundary between seasons, not a fault; report only short gaps.
            short = gaps[(gaps > step) & (gaps <= 48 * step)]
            if len(short):
                rep.add(f"gap longer than {expect_step}", time_col, int(len(short)), "left as a gap (reported)")

    for col, jump in (spike or {}).items():
        d_prev, d_next = df[col].diff().abs(), df[col].diff(-1).abs()
        bad = (d_prev > jump) & (d_next > jump)             # a lone value far from both neighbours
        if bad.any():
            rep.add(f"isolated jump over {jump}", col, int(bad.sum()), "set to missing")
            df.loc[bad, col] = np.nan

    for col, how in (fill or {}).items():
        n = int(df[col].isna().sum())
        if not n:
            continue
        if how == "interpolate":
            df[col] = df[col].interpolate(limit=6, limit_direction="both")
            left = int(df[col].isna().sum())
            rep.add("missing value", col, n, f"interpolated up to 6 steps ({left} left missing)")
        elif how == "zero":
            df[col] = df[col].fillna(0.0)
            rep.add("missing value", col, n, "set to zero")
        elif how == "drop":
            df = df[df[col].notna()]
            rep.add("missing value", col, n, "row dropped")

    df = df.reset_index(drop=True)
    rep.rows_out = len(df)
    return df, rep


def check_grid(arr: np.ndarray, name: str, *, low: float, high: float, fill: str = "neighbours") -> tuple[np.ndarray, Report]:
    """Clean one map layer: missing or out-of-range cells are filled from their neighbours."""
    rep = Report(name, rows_in=int(arr.size))
    a = np.array(arr, dtype=float)
    bad = ~np.isfinite(a)
    if bad.any():
        rep.add("missing cell", name, int(bad.sum()), "filled from neighbours")
    out = (a < low) | (a > high)
    out &= ~bad
    if out.any():
        rep.add(f"outside {low} to {high}", name, int(out.sum()), "filled from neighbours")
    hole = bad | out
    if hole.any() and fill == "neighbours":
        from scipy.ndimage import distance_transform_edt
        idx = distance_transform_edt(hole, return_distances=False, return_indices=True)
        a = a[tuple(idx)]                                     # each hole takes the nearest good cell's value
    rep.rows_out = int(a.size)
    return a, rep


def write_report(reports: list[Report], path, title: str = "Data-quality report", notes: str = "") -> None:
    total_in = sum(r.rows_in for r in reports)
    total_bad = sum(r.problems for r in reports)
    lines = [f"# {title}", "", notes, "",
             f"{len(reports)} datasets checked, {total_in:,} rows or cells, {total_bad:,} problems found and handled.", ""]
    lines += [r.to_markdown() for r in reports]
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
