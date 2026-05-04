from dataclasses import dataclass


@dataclass
class SimConfig:
    width: int = 1800
    height: int = 860
    fps: int = 60
    sim_hz: int = 30

    # Link settings.
    bandwidth_pps: float = 14.0  # packets/second
    base_latency_s: float = 0.16
    queue_size_packets: int = 14
    random_loss_chance: float = 0.0

    # Sender/controller defaults.
    initial_cwnd: float = 3.0
    initial_ssthresh: float = 14.0
    timeout_s: float = 3.0

    # Selector defaults.
    selector_hold_acks: int = 30

    # Optional Ollama integration (off by default).
    enable_ollama: bool = False
    ollama_url: str = "http://127.0.0.1:11434/api/generate"
    ollama_model: str = "llama3.2"
    ollama_timeout_s: float = 10.0
    ollama_interval_acks: int = 50

    # Scenario toggles.
    enable_random_loss_scenario: bool = False
    enable_dynamic_bandwidth_scenario: bool = False
