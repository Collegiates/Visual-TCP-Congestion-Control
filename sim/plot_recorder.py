from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass
class PlotPoint:
    transmission_round: int
    cwnd: float
    algorithm: str
    mode: str
    rtt_estimate: float
    throughput_pps: float
    loss_rate: float
    queue_occupancy: float
    ack_count: int


@dataclass
class AlgorithmChange:
    transmission_round: int
    old_algorithm: str
    new_algorithm: str
    reason: str


class PlotRecorder:
    def __init__(self, output_dir: str = "plots") -> None:
        self.output_dir = Path(output_dir)
        self.is_recording = False
        self.points: list[PlotPoint] = []
        self.algorithm_changes: list[AlgorithmChange] = []
        self.last_plot_path: str | None = None
        self.status_message = "Plot Recording: OFF"

    def reset(self) -> None:
        self.is_recording = False
        self.points.clear()
        self.algorithm_changes.clear()
        self.status_message = "Plot Recording: OFF"

    def start(self) -> None:
        self.is_recording = True
        self.points.clear()
        self.algorithm_changes.clear()
        self.status_message = "Plot Recording: ON"

    def stop(self) -> str | None:
        self.is_recording = False
        if len(self.points) < 2:
            self.status_message = "Not enough data to plot."
            return None
        return self.generate_plot()

    def toggle(self) -> str | None:
        if self.is_recording:
            return self.stop()
        self.start()
        return None

    def record(self, snapshot, algorithm: str, mode: str, selector_reason: str = "") -> None:
        if not self.is_recording:
            return

        transmission_round = len(self.points) + 1
        if self.points and self.points[-1].algorithm != algorithm:
            self.algorithm_changes.append(
                AlgorithmChange(
                    transmission_round=transmission_round,
                    old_algorithm=self.points[-1].algorithm,
                    new_algorithm=algorithm,
                    reason=selector_reason,
                )
            )

        self.points.append(
            PlotPoint(
                transmission_round=transmission_round,
                cwnd=snapshot.cwnd,
                algorithm=algorithm,
                mode=mode,
                rtt_estimate=snapshot.rtt_estimate,
                throughput_pps=snapshot.throughput_pps,
                loss_rate=snapshot.loss_rate,
                queue_occupancy=snapshot.queue_occupancy_ratio,
                ack_count=snapshot.ack_count,
            )
        )

    def generate_plot(self) -> str | None:
        try:
            import matplotlib

            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
        except Exception as exc:
            self.status_message = f"Plot failed: {exc}"
            return None

        self.output_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = self.output_dir / f"cwnd_transmission_rounds_{timestamp}.png"

        rounds = [p.transmission_round for p in self.points]
        cwnds = [p.cwnd for p in self.points]
        ymax = max(max(cwnds) * 1.12, 2.0)

        fig, ax = plt.subplots(figsize=(12, 6.8), dpi=140)
        ax.plot(rounds, cwnds, color="#1769aa", marker="o", markersize=3.5, linewidth=2.0, label="CWND")

        colors = {
            "Reno-like": "#9ad29a",
            "CUBIC-like": "#ffd280",
            "BBR-like": "#96c7ff",
        }
        segments = self._algorithm_segments()
        for start_round, end_round, algorithm in segments:
            color = colors.get(algorithm, "#dddddd")
            ax.axvspan(start_round - 0.5, end_round + 0.5, color=color, alpha=0.18)
            mid = (start_round + end_round) / 2
            ax.text(mid, ymax * 0.94, algorithm, ha="center", va="top", fontsize=9, color="#333333")

        for change in self.algorithm_changes:
            label = f"{self._short_name(change.old_algorithm)} -> {self._short_name(change.new_algorithm)}"
            ax.axvline(change.transmission_round, color="#333333", linestyle="--", linewidth=1.1, alpha=0.75)
            ax.text(
                change.transmission_round,
                ymax * 0.82,
                label,
                rotation=90,
                ha="right",
                va="top",
                fontsize=8,
                color="#222222",
            )

        ax.set_title("Transmission Round vs Congestion Window", fontsize=15, pad=14)
        ax.set_xlabel("Transmission Round", fontsize=12)
        ax.set_ylabel("Congestion Window (CWND)", fontsize=12)
        ax.set_ylim(bottom=0, top=ymax)
        ax.grid(True, linestyle="--", alpha=0.35)
        ax.legend(loc="upper left")
        fig.tight_layout()
        fig.savefig(output_path)
        plt.close(fig)

        self.last_plot_path = str(output_path)
        self.status_message = f"Last Plot: {self.last_plot_path}"
        return self.last_plot_path

    def _algorithm_segments(self) -> list[tuple[int, int, str]]:
        if not self.points:
            return []
        segments: list[tuple[int, int, str]] = []
        start_round = self.points[0].transmission_round
        current_algorithm = self.points[0].algorithm
        previous_round = start_round

        for point in self.points[1:]:
            if point.algorithm != current_algorithm:
                segments.append((start_round, previous_round, current_algorithm))
                start_round = point.transmission_round
                current_algorithm = point.algorithm
            previous_round = point.transmission_round

        segments.append((start_round, previous_round, current_algorithm))
        return segments

    @staticmethod
    def _short_name(algorithm: str) -> str:
        return algorithm.replace("-like", "")
