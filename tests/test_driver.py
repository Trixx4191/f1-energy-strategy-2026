import pytest

from src.driver import (
    brake_request_newtons, constant_deceleration_braking_point,
    deploy_request_kw, x_mode_request,
)

V_TAPER = 290.0 / 3.6
V_MAX = 337.0 / 3.6
CAP = 350.0


def test_deploy_only_at_full_throttle_with_budget():
    assert deploy_request_kw(1.0, 1.0, 50.0, CAP, V_TAPER, V_MAX) == CAP
    assert deploy_request_kw(0.95, 1.0, 50.0, CAP, V_TAPER, V_MAX) == 0.0
    assert deploy_request_kw(1.0, 0.0, 50.0, CAP, V_TAPER, V_MAX) == 0.0


def test_deploy_tapers_linearly_between_taper_and_override_speeds():
    mid = (V_TAPER + V_MAX) / 2
    assert deploy_request_kw(1.0, 1.0, mid, CAP, V_TAPER, V_MAX) == pytest.approx(CAP / 2)
    assert deploy_request_kw(1.0, 1.0, V_MAX, CAP, V_TAPER, V_MAX) == 0.0
    assert deploy_request_kw(1.0, 1.0, V_MAX + 5.0, CAP, V_TAPER, V_MAX) == 0.0


def test_x_mode_requested_only_in_legal_zone_at_high_throttle():
    assert x_mode_request(True, 1.0) == 1.0
    assert x_mode_request(True, 0.5) == 0.0
    assert x_mode_request(False, 1.0) == 0.0


def test_braking_point_matches_constant_deceleration_kinematics():
    # v^2 = v0^2 - 2 a d  ->  d = (80^2 - 30^2) / (2 * 40)
    assert constant_deceleration_braking_point(80.0, 30.0, 40.0) == pytest.approx(68.75)
    assert constant_deceleration_braking_point(30.0, 80.0, 40.0) == 0.0


def test_brake_request_only_inside_braking_window():
    # braking distance is 68.75 m from 80 -> 30 m/s at 40 m/s^2
    assert brake_request_newtons(0.0, 100.0, 80.0, 30.0, 40.0, 800.0) == 0.0
    assert brake_request_newtons(40.0, 100.0, 80.0, 30.0, 40.0, 800.0) == pytest.approx(32000.0)
    assert brake_request_newtons(110.0, 100.0, 80.0, 30.0, 40.0, 800.0) == 0.0
