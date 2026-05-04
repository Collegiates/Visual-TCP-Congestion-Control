from controllers.base import CongestionController


class RenoController(CongestionController):
    @property
    def name(self) -> str:
        return "Reno-like"

    def on_ack(self, sender_state, metrics) -> None:
        # Reno increases cwnd rapidly in slow start, then slowly in congestion avoidance.
        if sender_state.cwnd < sender_state.ssthresh:
            sender_state.cwnd += 0.9
        else:
            sender_state.cwnd += 0.85 / max(sender_state.cwnd, 1.0)

    def on_loss(self, sender_state, metrics, severe: bool = False) -> None:
        # Loss is interpreted as congestion in Reno, so cwnd is reduced sharply.
        sender_state.ssthresh = max(sender_state.cwnd / 2.0, 1.0)
        if severe:
            sender_state.cwnd = 1.0
        else:
            sender_state.cwnd = max(sender_state.cwnd / 2.0, 1.0)
