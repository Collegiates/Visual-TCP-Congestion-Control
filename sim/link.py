import random
from dataclasses import dataclass


@dataclass
class LinkEvent:
    packet_id: int
    reason: str  # "drop_random" | "drop_queue" | "arrive"


class BottleneckLink:
    def __init__(self, queue_size: int, bandwidth_pps: float, random_loss_chance: float = 0.0) -> None:
        self.queue_size = queue_size
        self.bandwidth_pps = bandwidth_pps
        self.random_loss_chance = random_loss_chance
        self.queue: list[tuple[int, float]] = []
        self._credit = 0.0

    def reset(self) -> None:
        self.queue.clear()
        self._credit = 0.0

    def enqueue(self, packet_id: int, now: float) -> LinkEvent:
        if random.random() < self.random_loss_chance:
            return LinkEvent(packet_id=packet_id, reason="drop_random")
        if len(self.queue) >= self.queue_size:
            return LinkEvent(packet_id=packet_id, reason="drop_queue")
        self.queue.append((packet_id, now))
        return LinkEvent(packet_id=packet_id, reason="arrive")

    def tick(self, dt: float, now: float) -> list[tuple[int, float]]:
        """Return packets that exit queue this tick as (packet_id, queue_exit_time)."""
        out: list[tuple[int, float]] = []
        self._credit += self.bandwidth_pps * dt
        send_count = int(self._credit)
        if send_count <= 0:
            return out
        self._credit -= send_count
        for _ in range(min(send_count, len(self.queue))):
            packet_id, _ = self.queue.pop(0)
            out.append((packet_id, now))
        return out

    @property
    def occupancy(self) -> int:
        return len(self.queue)

    @property
    def occupancy_ratio(self) -> float:
        if self.queue_size <= 0:
            return 0.0
        return len(self.queue) / self.queue_size
