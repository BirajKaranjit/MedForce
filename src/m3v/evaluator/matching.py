"""Unit of analysis and fault matching (ADR-004).

* A *cell* is (visit, view). A checker *flag* marks a cell as suspect.
* A fault is *detected* if its own view is flagged at its onset visit or within
  ``late_tolerance`` visits after it (early flags are false alarms: the fault did not exist yet).
* A flag is *covered* if its cell is active for, or inside the detection window of, a fault of
  the same view. Covered flags beyond the detection window are *repeat flags*, not detections.
* Every other flag is a *false alarm*. Cell tags (e.g. genuine-change types) let false alarms be
  broken down, so the headline "false alarms on genuine change" can be reported separately.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from m3v.faults.manifest import FaultEvent
from m3v.observed.vocab import ViewName


@dataclass(frozen=True, order=True)
class Cell:
    """One (visit, view) unit of analysis."""

    visit_id: str
    view: ViewName


@dataclass(frozen=True)
class CellScores:
    """Matching result for one patient (or a union of patients with disjoint visit IDs)."""

    detected: tuple[str, ...]
    missed: tuple[str, ...]
    false_alarm_cells: tuple[Cell, ...]
    repeat_flags: tuple[Cell, ...]
    n_flags: int

    @property
    def detection_rate(self) -> float | None:
        """Detected faults / all faults; ``None`` if there are no faults."""
        total = len(self.detected) + len(self.missed)
        return len(self.detected) / total if total else None

    @property
    def cell_precision(self) -> float | None:
        """Share of flags that are covered by a fault; ``None`` if nothing was flagged."""
        if not self.n_flags:
            return None
        return (self.n_flags - len(self.false_alarm_cells)) / self.n_flags


def fault_cells(fault: FaultEvent, visit_order: Sequence[str], late_tolerance: int = 1) -> set[Cell]:
    """Cells covered by a fault: its active cells plus its detection window."""
    start = list(visit_order).index(fault.onset_visit_id)
    window = {Cell(v, fault.view) for v in visit_order[start : start + late_tolerance + 1]}
    return window | {Cell(v, fault.view) for v in fault.active_visit_ids}


def score_flags(
    flags: Iterable[Cell],
    faults: Sequence[FaultEvent],
    visit_order: Sequence[str],
    late_tolerance: int = 1,
) -> CellScores:
    """Match checker flags against injected faults.

    Raises:
        ValueError: on an unknown visit ID, a negative tolerance, or duplicate flags.
    """
    if late_tolerance < 0:
        raise ValueError("late_tolerance must be >= 0")
    position = {v: i for i, v in enumerate(visit_order)}
    flag_list = list(flags)
    if len(set(flag_list)) != len(flag_list):
        raise ValueError("duplicate flags")
    for cell in flag_list:
        if cell.visit_id not in position:
            raise ValueError(f"flag refers to unknown visit {cell.visit_id!r}")
    window: dict[str, set[Cell]] = {}
    active: dict[str, set[Cell]] = {}
    for fault in faults:
        if fault.onset_visit_id not in position:
            raise ValueError(f"fault {fault.fault_id} onset visit is not in the visit order")
        start = position[fault.onset_visit_id]
        window[fault.fault_id] = {Cell(v, fault.view) for v in visit_order[start : start + late_tolerance + 1]}
        active[fault.fault_id] = {Cell(v, fault.view) for v in fault.active_visit_ids}
    flagged = set(flag_list)
    detected = tuple(f.fault_id for f in faults if window[f.fault_id] & flagged)
    missed = tuple(f.fault_id for f in faults if not window[f.fault_id] & flagged)
    detection_cells = set().union(*window.values()) if window else set()
    covered = detection_cells.union(*active.values()) if active else set()
    false_alarms = tuple(sorted(c for c in flagged if c not in covered))
    repeats = tuple(sorted(c for c in flagged if c in covered and c not in detection_cells))
    return CellScores(detected, missed, false_alarms, repeats, len(flag_list))


def false_alarms_by_tag(false_alarm_cells: Iterable[Cell], cell_tags: Mapping[Cell, frozenset[str]]) -> dict[str, int]:
    """Count false-alarm cells per tag; cells without tags count under ``"untagged"``."""
    counts: dict[str, int] = {}
    for cell in false_alarm_cells:
        for tag in cell_tags.get(cell, frozenset()) or frozenset({"untagged"}):
            counts[tag] = counts.get(tag, 0) + 1
    return counts
