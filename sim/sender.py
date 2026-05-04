from dataclasses import dataclass, field


@dataclass
class SenderState:
    # cwnd is the amount of data (in packet units) we allow in flight.
    cwnd: float
    ssthresh: float
    next_packet_id: int = 1
    inflight: dict[int, float] = field(default_factory=dict)
    dup_acks: int = 0
    last_acked: int = 0


class Sender:
    def __init__(self, initial_cwnd: float, initial_ssthresh: float, timeout_s: float) -> None:
        self.initial_cwnd = initial_cwnd
        self.initial_ssthresh = initial_ssthresh
        self.timeout_s = timeout_s
        self.state = SenderState(cwnd=initial_cwnd, ssthresh=initial_ssthresh)

    def reset(self) -> None:
        self.state = SenderState(cwnd=self.initial_cwnd, ssthresh=self.initial_ssthresh)

    def send_budget(self) -> int:
        return max(0, int(self.state.cwnd) - len(self.state.inflight))

    def on_send(self, packet_id: int, now: float) -> None:
        self.state.inflight[packet_id] = now

    def on_ack(self, ack_id: int) -> float | None:
        send_t = self.state.inflight.pop(ack_id, None)
        if ack_id > self.state.last_acked:
            self.state.last_acked = ack_id
            self.state.dup_acks = 0
        else:
            self.state.dup_acks += 1
        return send_t

    def timed_out_packets(self, now: float) -> list[int]:
        out = []
        for packet_id, send_t in list(self.state.inflight.items()):
            if now - send_t >= self.timeout_s:
                out.append(packet_id)
        return out

    @property
    def inflight_count(self) -> int:
        return len(self.state.inflight)
