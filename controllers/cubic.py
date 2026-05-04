from controllers.base import CongestionController


class CubicLikeController(CongestionController):
    def __init__(self) -> None:
        self.prev_max_cwnd = 12.0

    @property
    def name(self) -> str:
        return "CUBIC-like"

    def on_ack(self, sender_state, metrics) -> None:
        gap = max(0.0, self.prev_max_cwnd - sender_state.cwnd)
        if gap > 5.0:
            sender_state.cwnd += 0.72
        elif gap > 1.5:
            sender_state.cwnd += 0.32
        else:
            sender_state.cwnd += 0.11

    def on_loss(self, sender_state, metrics, severe: bool = False) -> None:
        self.prev_max_cwnd = max(self.prev_max_cwnd, sender_state.cwnd)
        sender_state.ssthresh = max(sender_state.cwnd * 0.78, 1.0)
        if severe:
            sender_state.cwnd = max(sender_state.cwnd * 0.70, 1.0)
        else:
            sender_state.cwnd = max(sender_state.cwnd * 0.84, 1.0)
