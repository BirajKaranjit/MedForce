from __future__ import annotations

import pytest

from m3v.evaluator.matching import Cell, false_alarms_by_tag, score_flags
from m3v.faults.manifest import FaultEvent, FaultType
from m3v.observed.vocab import ViewName

ORDER = ["V1", "V2", "V3", "V4", "V5"]
LAB = FaultEvent(
    fault_id="F-lab", fault_type=FaultType.LAB_SHIFT, patient_id="P1", view=ViewName.LABS,
    active_visit_ids=("V2", "V3", "V4", "V5"), severity=3.0,
)  # fmt: skip
LETTER = FaultEvent(
    fault_id="F-let", fault_type=FaultType.LETTER_NUMBER_ERROR, patient_id="P1",
    view=ViewName.LETTER, active_visit_ids=("V3",), severity=1.0,
)  # fmt: skip


def test_detection_at_onset_and_no_false_alarms() -> None:
    s = score_flags([Cell("V2", ViewName.LABS)], [LAB, LETTER], ORDER)
    assert s.detected == ("F-lab",) and s.missed == ("F-let",)
    assert s.false_alarm_cells == () and s.cell_precision == 1.0 and s.detection_rate == 0.5


def test_early_flag_is_a_false_alarm_and_does_not_detect() -> None:
    s = score_flags([Cell("V1", ViewName.LABS)], [LAB], ORDER)
    assert s.detected == () and s.missed == ("F-lab",)
    assert s.false_alarm_cells == (Cell("V1", ViewName.LABS),)


def test_one_visit_late_still_detects_but_two_visits_late_is_a_repeat_flag() -> None:
    late = score_flags([Cell("V3", ViewName.LABS)], [LAB], ORDER)
    assert late.detected == ("F-lab",)
    too_late = score_flags([Cell("V4", ViewName.LABS)], [LAB], ORDER)
    assert too_late.missed == ("F-lab",)
    assert too_late.repeat_flags == (Cell("V4", ViewName.LABS),) and not too_late.false_alarm_cells


def test_single_visit_fault_detected_one_visit_late_without_false_alarm() -> None:
    s = score_flags([Cell("V4", ViewName.LETTER)], [LETTER], ORDER)
    assert s.detected == ("F-let",) and s.false_alarm_cells == ()


def test_wrong_view_is_a_false_alarm() -> None:
    s = score_flags([Cell("V2", ViewName.IMAGE)], [LAB], ORDER)
    assert s.false_alarm_cells == (Cell("V2", ViewName.IMAGE),) and s.missed == ("F-lab",)


def test_no_flags_means_no_precision_and_no_faults_means_no_rate() -> None:
    s = score_flags([], [], ORDER)
    assert s.cell_precision is None and s.detection_rate is None


def test_false_alarms_by_tag_separates_genuine_change() -> None:
    cells = [Cell("V3", ViewName.IMAGE), Cell("V4", ViewName.IMAGE)]
    tags = {Cell("V3", ViewName.IMAGE): frozenset({"G1_flare_lagged_image"})}
    assert false_alarms_by_tag(cells, tags) == {"G1_flare_lagged_image": 1, "untagged": 1}


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError):
        score_flags([Cell("V9", ViewName.LABS)], [], ORDER)
    with pytest.raises(ValueError):
        score_flags([], [LAB], ORDER, late_tolerance=-1)
    with pytest.raises(ValueError):
        score_flags([Cell("V2", ViewName.LABS)] * 2, [], ORDER)
    with pytest.raises(ValueError):
        score_flags([], [LAB], ["V1"])
