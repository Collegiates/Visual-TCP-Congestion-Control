from dataclasses import dataclass


@dataclass
class ScenarioState:
    time_since_bw_change: float = 0.0
    time_since_congestion_burst: float = 0.0
    congestion_active: bool = False


class ScenarioManager:
    def __init__(self) -> None:
        self.state = ScenarioState()

    def reset(self) -> None:
        self.state = ScenarioState()

    def apply(
        self,
        dt: float,
        now: float,
        config,
        link,
        sudden_congestion_enabled: bool = True,
    ) -> None:
        # Stable link is the default baseline.
        if config.enable_dynamic_bandwidth_scenario:
            self.state.time_since_bw_change += dt
            if self.state.time_since_bw_change >= 5.0:
                self.state.time_since_bw_change = 0.0
                # Dynamic bandwidth scenario changes capacity every few seconds.
                if link.bandwidth_pps > 13:
                    link.bandwidth_pps = 8.5
                elif link.bandwidth_pps > 10:
                    link.bandwidth_pps = 16.5
                else:
                    link.bandwidth_pps = 13.0

        # Sudden congestion event: periodically shrink queue/bandwidth briefly.
        if sudden_congestion_enabled:
            self.state.time_since_congestion_burst += dt
            if not self.state.congestion_active and self.state.time_since_congestion_burst > 12.0:
                self.state.congestion_active = True
                self.state.time_since_congestion_burst = 0.0
                link.bandwidth_pps = max(6.0, link.bandwidth_pps * 0.60)
                link.queue_size = max(7, int(link.queue_size * 0.65))
            elif self.state.congestion_active and self.state.time_since_congestion_burst > 2.8:
                self.state.congestion_active = False
                self.state.time_since_congestion_burst = 0.0
                link.bandwidth_pps = min(20.0, link.bandwidth_pps * 1.45)
                link.queue_size = min(20, int(link.queue_size * 1.55))

        link.random_loss_chance = config.random_loss_chance if config.enable_random_loss_scenario else 0.0
