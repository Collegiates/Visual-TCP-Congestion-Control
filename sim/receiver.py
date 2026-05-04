class Receiver:
    def __init__(self) -> None:
        self.last_received = 0

    def reset(self) -> None:
        self.last_received = 0

    def receive_data(self, packet_id: int) -> int:
        # In this educational model, each DATA packet gets a direct ACK.
        # This preserves one-to-one accounting for RTT and loss metrics.
        if packet_id > self.last_received:
            self.last_received = packet_id
        return packet_id
