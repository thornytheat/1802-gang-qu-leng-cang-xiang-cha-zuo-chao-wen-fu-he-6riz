from reeferscan.cabinet_features.derivations import reefer_derive,reefer_scaled_inputs
from reeferscan.socket_round.service import reefer_demand_and_limits

import pytest

reefer_READINGS = (8.5, 4.5, 13.5, 18.0)


def test_thermal_gap_at_working_midpoint():
    reefer_actual = reefer_derive(reefer_READINGS)[4]
    assert reefer_actual == pytest.approx(0.25)
    assert reefer_scaled_inputs(reefer_READINGS)[0] == pytest.approx(0.5)
    assert reefer_derive(reefer_READINGS)[0] == pytest.approx(0.5)

def test_repeat_disconnect_at_working_midpoint():
    reefer_actual = reefer_derive(reefer_READINGS)[5]
    assert reefer_actual == pytest.approx(0.25)
    assert reefer_scaled_inputs(reefer_READINGS)[1] == pytest.approx(0.5)
    assert reefer_derive(reefer_READINGS)[1] == pytest.approx(0.5)

def test_load_imbalance_at_working_midpoint():
    reefer_actual = reefer_derive(reefer_READINGS)[6]
    assert reefer_actual == pytest.approx(0.25)
    assert reefer_scaled_inputs(reefer_READINGS)[2] == pytest.approx(0.5)
    assert reefer_derive(reefer_READINGS)[2] == pytest.approx(0.5)

def test_unsealed_load_at_working_midpoint():
    reefer_actual = reefer_derive(reefer_READINGS)[7]
    assert reefer_actual == pytest.approx(0.25)
    assert reefer_scaled_inputs(reefer_READINGS)[3] == pytest.approx(0.5)
    assert reefer_derive(reefer_READINGS)[3] == pytest.approx(0.5)


def test_socket_round_independent_dimension_capacity():
    reefer_required, reefer_minutes, threshold, reefer_rank, reefer_flags = reefer_demand_and_limits(reefer_READINGS,11.,(4.,16.))
    assert reefer_required == pytest.approx(13.0)
    assert reefer_minutes == 56
    assert reefer_required > 0 and reefer_minutes > 0
    assert not reefer_flags and reefer_rank > 0

def test_cabinet_features_source_boundaries():
    reefer_floor, reefer_ceiling = (1.0, 0.0, 1.0, 0.0), (16.0, 9.0, 26.0, 36.0)
    assert reefer_scaled_inputs(reefer_floor) == (0.,0.,0.,0.)
    assert reefer_scaled_inputs(reefer_ceiling) == (1.,1.,1.,1.)
    assert len(reefer_derive(reefer_floor)) == len(reefer_derive(reefer_ceiling)) == 8
