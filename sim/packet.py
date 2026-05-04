from dataclasses import dataclass


@dataclass
class Packet:
    packet_id: int
    kind: str  # "data" or "ack"
    created_t: float
    x: float
    y: float
    target_x: float
    target_y: float
    send_t: float

    ack_for: int | None = None
    dropped: bool = False
    delivered: bool = False

    def progress(self, now: float) -> float:
        duration = max(1e-6, now - self.send_t)
        total = max(1e-6, self.target_x - self.x) if self.kind == "data" else max(1e-6, self.x - self.target_x)
        return duration / max(1e-6, abs(total))
