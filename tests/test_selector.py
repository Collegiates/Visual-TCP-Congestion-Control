from controllers.ollama_selector import OllamaSelector
from controllers.selector import DeterministicSelector
from sim.config import SimConfig


class M:
    def __init__(
        self,
        ack_count=100,
        loss_rate=0.0,
        rtt_estimate=0.2,
        base_latency_s=0.2,
        queue_occupancy_ratio=0.2,
        throughput_pps=3.0,
        bandwidth_pps=10.0,
        cwnd=5.0,
        rtt_trend="stable",
        queue_trend="stable",
    ):
        self.ack_count = ack_count
        self.loss_rate = loss_rate
        self.rtt_estimate = rtt_estimate
        self.base_latency_s = base_latency_s
        self.queue_occupancy_ratio = queue_occupancy_ratio
        self.throughput_pps = throughput_pps
        self.bandwidth_pps = bandwidth_pps
        self.cwnd = cwnd
        self.rtt_trend = rtt_trend
        self.queue_trend = queue_trend
        self.rtt_trend_delta = 0.0
        self.queue_trend_delta = 0.0


def test_selector_prefers_bbr_when_loss_high_but_queue_not_high():
    s = DeterministicSelector(min_hold_acks=0)
    m = M(loss_rate=0.2, queue_occupancy_ratio=0.3)
    choice, _ = s.choose(m)
    assert choice == "bbr"


def test_selector_prefers_reno_when_queue_and_rtt_rising():
    s = DeterministicSelector(min_hold_acks=0)
    m = M(loss_rate=0.01, queue_occupancy_ratio=0.9, rtt_estimate=0.4, base_latency_s=0.2, rtt_trend="rising")
    choice, _ = s.choose(m)
    assert choice == "reno"


def test_selector_prefers_cubic_for_stable_underutilized_link():
    s = DeterministicSelector(min_hold_acks=0)
    m = M(loss_rate=0.0, queue_occupancy_ratio=0.2, throughput_pps=2.0, bandwidth_pps=12.0)
    choice, _ = s.choose(m)
    assert choice == "cubic"


def test_selector_prefers_cubic_for_high_but_stable_rtt_with_headroom():
    s = DeterministicSelector(min_hold_acks=0)
    m = M(
        loss_rate=0.0,
        queue_occupancy_ratio=0.3,
        rtt_estimate=0.5,
        base_latency_s=0.2,
        throughput_pps=3.0,
        bandwidth_pps=12.0,
        rtt_trend="stable",
        queue_trend="stable",
    )
    choice, reason = s.choose(m)

    assert choice == "cubic"
    assert "stable RTT" in reason


def test_selector_hysteresis_hold_time():
    s = DeterministicSelector(min_hold_acks=50)
    first = M(ack_count=100, loss_rate=0.0, queue_occupancy_ratio=0.2, throughput_pps=2.0, bandwidth_pps=12.0)
    c1, _ = s.choose(first)
    assert c1 == "cubic"

    # Should hold even if signal changes before hold threshold.
    second = M(ack_count=120, loss_rate=0.3, queue_occupancy_ratio=0.2)
    c2, _ = s.choose(second)
    assert c2 == "cubic"


def test_ollama_fallback_when_disabled():
    cfg = SimConfig()
    cfg.enable_ollama = False
    fallback = DeterministicSelector(min_hold_acks=0)
    ollama = OllamaSelector(cfg, fallback)

    m = M(loss_rate=0.0, queue_occupancy_ratio=0.2, throughput_pps=2.0, bandwidth_pps=12.0)
    choice, reason = ollama.choose(m)
    assert choice in {"reno", "cubic", "bbr"}
    assert isinstance(reason, str)


def test_ollama_selector_parses_json_wrapped_in_text():
    parsed = OllamaSelector._parse_json_response('extra {"choice":"bbr","reason":"short"} trailing')
    assert parsed == {"choice": "bbr", "reason": "short"}


def test_ollama_guardrail_rejects_bbr_without_loss():
    summary = {
        "loss_rate": 0.0,
        "queue_occupancy_ratio": 0.1,
        "throughput_to_bandwidth_ratio": 0.3,
        "rtt_trend": "stable",
        "queue_trend": "stable",
    }
    choice, reason = OllamaSelector._apply_guardrails(
        "bbr",
        summary,
        fallback_choice="cubic",
        fallback_reason="stable link with throughput headroom",
    )

    assert choice == "cubic"
    assert reason is not None


def test_ollama_guardrail_moves_reno_to_cubic_for_stable_headroom():
    summary = {
        "loss_rate": 0.0,
        "queue_occupancy_ratio": 0.1,
        "throughput_to_bandwidth_ratio": 0.3,
        "rtt_trend": "stable",
        "queue_trend": "stable",
    }
    choice, reason = OllamaSelector._apply_guardrails(
        "reno",
        summary,
        fallback_choice="cubic",
        fallback_reason="stable link with throughput headroom",
    )

    assert choice == "cubic"
    assert reason is not None


def test_ollama_interval_defaults_to_50_acks():
    cfg = SimConfig()
    selector = OllamaSelector(cfg, DeterministicSelector(min_hold_acks=0))
    selector.last_query_ack = 100

    assert not selector.should_query(149)
    assert selector.should_query(150)


def test_ollama_force_next_query_overrides_interval():
    cfg = SimConfig()
    selector = OllamaSelector(cfg, DeterministicSelector(min_hold_acks=0))
    selector.last_query_ack = 100

    selector.force_next_query("queue overflow drop")

    assert selector.should_query(101)
    assert selector.status == "queued"


def test_ollama_guardrail_rejects_reno_for_high_but_stable_rtt():
    summary = {
        "loss_rate": 0.0,
        "queue_occupancy_ratio": 0.2,
        "throughput_to_bandwidth_ratio": 0.3,
        "rtt_trend": "stable",
        "queue_trend": "stable",
    }
    choice, reason = OllamaSelector._apply_guardrails(
        "reno",
        summary,
        fallback_choice="cubic",
        fallback_reason="stable RTT with throughput headroom",
    )

    assert choice == "cubic"
    assert reason is not None
