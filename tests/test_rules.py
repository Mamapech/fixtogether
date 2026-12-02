import numpy as np
import pytest

from ai.estimate import estimate_repair, severity_from_area
from ai.metrics import confusion_matrix, summarize
from app.routes.auth import valid_thai_id
from app.services.zones import distance_km
from app.status import StatusError, check_case_move, check_work_order_move


def test_case_follows_state_diagram():
    path = ["pending_review", "case_created", "assigned", "in_progress", "under_inspection", "closed"]
    for current, target in zip(path, path[1:]):
        check_case_move(current, target)


def test_case_cannot_skip_steps():
    with pytest.raises(StatusError):
        check_case_move("pending_review", "closed")
    with pytest.raises(StatusError):
        check_case_move("closed", "in_progress")


def test_revision_goes_back_to_technician():
    check_case_move("under_inspection", "revision")
    check_work_order_move("submitted", "revision")
    check_work_order_move("revision", "submitted")


def test_thai_id_checksum():
    assert valid_thai_id("1103700012346")
    assert not valid_thai_id("1103700012345")
    assert not valid_thai_id("12345")


def test_bigger_damage_is_more_severe_and_costs_more():
    assert severity_from_area("pothole", 0.02) == "low"
    assert severity_from_area("pothole", 0.5) == "critical"
    small, _ = estimate_repair("pothole", "low", 0.02)
    big, days = estimate_repair("pothole", "critical", 0.5)
    assert big > small
    assert days == 5
    assert small % 500 == 0


def test_distance_between_known_points():
    km = distance_km(13.7563, 100.5018, 13.1219, 100.9187)
    assert 80 < km < 90


def test_metrics_damaged_vs_normal():
    classes = ["crack", "normal", "pothole"]
    targets = [0, 0, 1, 1, 2, 2]
    preds = [2, 0, 1, 0, 2, 2]
    result = summarize(confusion_matrix(targets, preds, 3), classes)
    assert result["accuracy"] == pytest.approx(4 / 6)
    assert result["damaged_vs_normal_accuracy"] == pytest.approx(5 / 6)
    assert result["missed_damage_rate"] == 0
    assert np.array(result["confusion_matrix"]).sum() == 6
