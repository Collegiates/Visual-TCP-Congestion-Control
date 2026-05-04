from controllers.base import CongestionController


class BBRLikeController(CongestionController):
    def __init__(self) -> None:
        self.min_rtt = 0.0
        self.bw_est_pps = 1.0

    @property
    def name(self) -> str:
        return "BBR-like"

    def on_ack(self, sender_state, metrics) -> None:
        if metrics.rtt_estimate > 0:
            if self.min_rtt <= 0:
                self.min_rtt = metrics.rtt_estimate
            else:
                self.min_rtt = min(self.min_rtt, metrics.rtt_estimate)

        self.bw_est_pps = max(0.5, 0.82 * self.bw_est_pps + 0.18 * max(0.5, metrics.throughput_pps))
        bdp = self.bw_est_pps * max(self.min_rtt, 0.08)
        target = max(2.0, bdp * 1.08)

        # BBR-like behavior: move cwnd toward model target instead of blindly filling queues.
        sender_state.cwnd = 0.90 * sender_state.cwnd + 0.10 * target
        sender_state.ssthresh = max(sender_state.cwnd, 2.0)

    def on_loss(self, sender_state, metrics, severe: bool = False) -> None:
        factor = 0.95 if not severe else 0.82
        sender_state.cwnd = max(1.5, sender_state.cwnd * factor)
        sender_state.ssthresh = max(sender_state.cwnd, 2.0)
