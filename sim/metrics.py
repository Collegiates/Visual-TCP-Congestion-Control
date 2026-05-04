from collections import deque
from dataclasses import dataclass


@dataclass
class NetworkMetricsSnapshot:
    cwnd: float
    ssthresh: float
    inflight: int
    ack_count: int
    rtt_estimate: float
    rtt_trend: str
    rtt_trend_delta: float
    throughput_pps: float
    loss_rate: float
    queue_occupancy_ratio: float
    queue_trend: str
    queue_trend_delta: float
    queue_occupancy_packets: int
    queue_capacity_packets: int
    bandwidth_pps: float
    base_latency_s: float
    random_loss_chance: float
    data_sent: int
    data_acked: int
    data_dropped: int
    ack_packets_sent: int
    ack_packets_received: int
    ack_dropped: int
    unaccounted_data_packets: int


class MetricsTracker:
    def __init__(self, history_len: int = 240) -> None:
        self.history_len = history_len
        self.cwnd_hist: deque[float] = deque(maxlen=history_len)
        self.rtt_hist: deque[float] = deque(maxlen=history_len)
        self.queue_hist: deque[float] = deque(maxlen=history_len)
        self._ack_times: deque[float] = deque(maxlen=400)
        self.ack_count = 0
        self.rtt_estimate = 0.0
        self.data_sent = 0
        self.data_acked = 0
        self.data_dropped = 0
        self.ack_packets_sent = 0
        self.ack_packets_received = 0
        self.ack_dropped = 0

    def reset(self) -> None:
        self.cwnd_hist.clear()
        self.rtt_hist.clear()
        self.queue_hist.clear()
        self._ack_times.clear()
        self.ack_count = 0
        self.rtt_estimate = 0.0
        self.data_sent = 0
        self.data_acked = 0
        self.data_dropped = 0
        self.ack_packets_sent = 0
        self.ack_packets_received = 0
        self.ack_dropped = 0

    def on_data_sent(self) -> None:
        self.data_sent += 1

    def on_ack_packet_sent(self) -> None:
        self.ack_packets_sent += 1

    def on_ack_packet_received(self) -> None:
        self.ack_packets_received += 1

    def on_data_acked(self, now: float, rtt_sample: float) -> None:
        self.ack_count += 1
        self.data_acked += 1
        self._ack_times.append(now)
        if self.rtt_estimate <= 0:
            self.rtt_estimate = rtt_sample
        else:
            self.rtt_estimate = 0.85 * self.rtt_estimate + 0.15 * rtt_sample

    def on_data_drop(self) -> None:
        self.data_dropped += 1

    def on_ack_drop(self) -> None:
        self.ack_dropped += 1

    def push_timeseries(self, cwnd: float, rtt_estimate: float, queue_ratio: float) -> None:
        self.cwnd_hist.append(cwnd)
        self.rtt_hist.append(rtt_estimate)
        self.queue_hist.append(queue_ratio)

    def throughput_pps(self, now: float, window: float = 2.0) -> float:
        while self._ack_times and now - self._ack_times[0] > window:
            self._ack_times.popleft()
        return len(self._ack_times) / window

    def loss_rate(self) -> float:
        # Loss rate is defined on completed DATA outcomes.
        completed = self.data_acked + self.data_dropped
        if completed <= 0:
            return 0.0
        return self.data_dropped / completed

    def trend(self, values: deque[float], epsilon: float) -> tuple[str, float]:
        if len(values) < 12:
            return "unknown", 0.0
        half = min(12, len(values) // 2)
        older = list(values)[-2 * half : -half]
        newer = list(values)[-half:]
        if not older or not newer:
            return "unknown", 0.0
        delta = (sum(newer) / len(newer)) - (sum(older) / len(older))
        if delta > epsilon:
            return "rising", delta
        if delta < -epsilon:
            return "falling", delta
        return "stable", delta

    def snapshot(
        self,
        now: float,
        cwnd: float,
        ssthresh: float,
        inflight: int,
        queue_ratio: float,
        bandwidth_pps: float,
        base_latency_s: float,
        random_loss_chance: float,
        queue_occupancy_packets: int = 0,
        queue_capacity_packets: int = 0,
        unaccounted_data_packets: int = 0,
    ) -> NetworkMetricsSnapshot:
        rtt_trend, rtt_delta = self.trend(self.rtt_hist, epsilon=0.015)
        queue_trend, queue_delta = self.trend(self.queue_hist, epsilon=0.04)
        return NetworkMetricsSnapshot(
            cwnd=cwnd,
            ssthresh=ssthresh,
            inflight=inflight,
            ack_count=self.ack_count,
            rtt_estimate=self.rtt_estimate,
            rtt_trend=rtt_trend,
            rtt_trend_delta=rtt_delta,
            throughput_pps=self.throughput_pps(now),
            loss_rate=self.loss_rate(),
            queue_occupancy_ratio=queue_ratio,
            queue_trend=queue_trend,
            queue_trend_delta=queue_delta,
            queue_occupancy_packets=queue_occupancy_packets,
            queue_capacity_packets=queue_capacity_packets,
            bandwidth_pps=bandwidth_pps,
            base_latency_s=base_latency_s,
            random_loss_chance=random_loss_chance,
            data_sent=self.data_sent,
            data_acked=self.data_acked,
            data_dropped=self.data_dropped,
            ack_packets_sent=self.ack_packets_sent,
            ack_packets_received=self.ack_packets_received,
            ack_dropped=self.ack_dropped,
            unaccounted_data_packets=unaccounted_data_packets,
        )
