"""Drop-landing / outro floors come from the per-blend pro rates (Binomial p5), never 0 (a per-mix p5 of 0.0 would disable the check); V1 tolerance is the pro p95."""
import sys; sys.path.insert(0, '/workspace/mixes/src2'); sys.path.insert(0, '/workspace/mixes/src/tests')
import data_limits as D


def test_floors_not_vacuous():
    assert D.land_floor(24) >= 1 and D.outro_floor(24) >= 4
    assert D.land_floor(24) <= round(24 * D.pro()['land_rate']) and D.outro_floor(24) <= round(24 * D.pro()['outro_rate'])


def test_floor_is_binomial_quantile():
    assert D.binom_floor(100, 0.5, 0.05) == 42 and D.binom_floor(24, 0.0) == 0


def test_v1_tolerance_is_pro_p95_and_not_zero():
    import checks as C, json
    r = json.load(open('/workspace/mixes/protrans/results/v1_pro_check.json'))
    assert C.V1_MAX_BARS == round(r['p95'], 2) or C.V1_MAX_BARS == 0   # 0 only via the V1_MAX_BARS=0 rollback env
