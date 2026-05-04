from controllers.bbr import BBRLikeController
from controllers.cubic import CubicLikeController
from controllers.reno import RenoController


class DummyState:
    def __init__(self, cwnd=4.0, ssthresh=16.0):
        self.cwnd = cwnd
        self.ssthresh = ssthresh


class DummyMetrics:
    def __init__(self, throughput_pps=8.0, rtt_estimate=0.15):
        self.throughput_pps = throughput_pps
        self.rtt_estimate = rtt_estimate


def test_reno_slow_start_then_avoidance():
    c = RenoController()
    s = DummyState(cwnd=2.0, ssthresh=8.0)
    m = DummyMetrics()

    c.on_ack(s, m)
    assert 2.8 <= s.cwnd <= 3.0

    s.cwnd = 9.0
    c.on_ack(s, m)
    assert s.cwnd > 9.0
    assert s.cwnd < 9.2


def test_reno_loss_and_timeout():
    c = RenoController()
    s = DummyState(cwnd=10.0, ssthresh=16.0)
    c.on_loss(s, DummyMetrics(), severe=False)
    assert 4.9 <= s.cwnd <= 5.1
    assert 4.9 <= s.ssthresh <= 5.1

    c.on_timeout(s, DummyMetrics())
    assert s.cwnd == 1.0


def test_cubic_like_less_harsh_than_reno_on_loss():
    reno = RenoController()
    cubic = CubicLikeController()

    s_r = DummyState(cwnd=12.0, ssthresh=16.0)
    s_c = DummyState(cwnd=12.0, ssthresh=16.0)
    m = DummyMetrics()

    reno.on_loss(s_r, m, severe=False)
    cubic.on_loss(s_c, m, severe=False)
    assert s_c.cwnd > s_r.cwnd


def test_bbr_like_moves_toward_bdp_target():
    b = BBRLikeController()
    s = DummyState(cwnd=2.0, ssthresh=2.0)
    m = DummyMetrics(throughput_pps=20.0, rtt_estimate=0.50)

    before = s.cwnd
    for _ in range(6):
        b.on_ack(s, m)
    assert s.cwnd > before
    assert s.cwnd > 2.0
