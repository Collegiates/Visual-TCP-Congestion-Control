from abc import ABC, abstractmethod


class CongestionController(ABC):
    @property
    @abstractmethod
    def name(self) -> str:
        raise NotImplementedError

    @abstractmethod
    def on_ack(self, sender_state, metrics) -> None:
        raise NotImplementedError

    @abstractmethod
    def on_loss(self, sender_state, metrics, severe: bool = False) -> None:
        raise NotImplementedError

    def on_timeout(self, sender_state, metrics) -> None:
        self.on_loss(sender_state, metrics, severe=True)

    def tick(self, sender_state, metrics) -> None:
        pass
