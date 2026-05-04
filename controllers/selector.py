from dataclasses import dataclass


@dataclass
class SelectorState:
    current_choice: str = "reno"
    last_switch_ack: int = 0


class DeterministicSelector:
    def __init__(self, min_hold_acks: int = 20) -> None:
        self.min_hold_acks = min_hold_acks
        self.state = SelectorState()

    def reset(self) -> None:
        self.state = SelectorState()

    def choose(self, metrics) -> tuple[str, str]:
        ack_gap = metrics.ack_count - self.state.last_switch_ack
        if ack_gap < self.min_hold_acks:
            return self.state.current_choice, "hold-time hysteresis"

        rtt_trend = getattr(metrics, "rtt_trend", "unknown")
        queue_trend = getattr(metrics, "queue_trend", "unknown")
        rtt_rising = rtt_trend == "rising"
        rtt_stable_or_falling = rtt_trend in {"stable", "falling"}
        queue_rising = queue_trend == "rising"

        high_loss_stable_rtt = (
            metrics.loss_rate > 0.08
            and metrics.rtt_estimate > 0
            and metrics.queue_occupancy_ratio < 0.58
            and not rtt_rising
        )
        queue_and_rtt_rising = metrics.queue_occupancy_ratio > 0.66 and (rtt_rising or queue_rising)
        stable_low_throughput = metrics.loss_rate < 0.025 and metrics.queue_occupancy_ratio < 0.42 and metrics.throughput_pps < metrics.bandwidth_pps * 0.60
        high_but_stable_rtt_headroom = (
            metrics.loss_rate < 0.03
            and metrics.queue_occupancy_ratio < 0.55
            and metrics.throughput_pps < metrics.bandwidth_pps * 0.75
            and rtt_stable_or_falling
        )

        choice = "reno"
        reason = "unstable/uncertain, safe fallback"
        if high_loss_stable_rtt:
            choice = "bbr"
            reason = "high loss but no queue growth"
        elif queue_and_rtt_rising:
            choice = "reno"
            reason = "queue/rtt rising, avoid aggressive growth"
        elif stable_low_throughput or high_but_stable_rtt_headroom:
            choice = "cubic"
            reason = "stable RTT with throughput headroom"

        if choice != self.state.current_choice:
            self.state.current_choice = choice
            self.state.last_switch_ack = metrics.ack_count
        return self.state.current_choice, reason
