import random
import sys
from dataclasses import dataclass

import pygame

from controllers.bbr import BBRLikeController
from controllers.cubic import CubicLikeController
from controllers.ollama_selector import OllamaSelector
from controllers.reno import RenoController
from controllers.selector import DeterministicSelector
from sim.config import SimConfig
from sim.link import BottleneckLink
from sim.metrics import MetricsTracker
from sim.plot_recorder import PlotRecorder
from sim.receiver import Receiver
from sim.scenarios import ScenarioManager
from sim.sender import Sender
from ui.pygame_view import PygameView


@dataclass
class TransitPacket:
    packet_id: int
    kind: str
    x: float
    y: float
    target_x: float
    speed: float
    start_t: float
    ack_for: int | None = None
    data_send_t: float | None = None
    counted_dropped: bool = False
    arrive_t: float | None = None


class MetricsAdapter:
    def __init__(self, snapshot, tracker):
        self.cwnd = getattr(snapshot, "cwnd", 0.0)
        self.ssthresh = getattr(snapshot, "ssthresh", 0.0)
        self.inflight = getattr(snapshot, "inflight", 0)
        self.ack_count = getattr(snapshot, "ack_count", 0)
        self.rtt_estimate = getattr(snapshot, "rtt_estimate", 0.0)
        self.rtt_trend = getattr(snapshot, "rtt_trend", "unknown")
        self.rtt_trend_delta = getattr(snapshot, "rtt_trend_delta", 0.0)
        self.throughput_pps = getattr(snapshot, "throughput_pps", 0.0)
        self.loss_rate = getattr(snapshot, "loss_rate", 0.0)
        self.queue_occupancy_ratio = getattr(snapshot, "queue_occupancy_ratio", 0.0)
        self.queue_trend = getattr(snapshot, "queue_trend", "unknown")
        self.queue_trend_delta = getattr(snapshot, "queue_trend_delta", 0.0)
        self.queue_occupancy_packets = getattr(snapshot, "queue_occupancy_packets", 0)
        self.queue_capacity_packets = getattr(snapshot, "queue_capacity_packets", 0)
        self.bandwidth_pps = getattr(snapshot, "bandwidth_pps", 0.0)
        self.base_latency_s = getattr(snapshot, "base_latency_s", 0.0)
        self.random_loss_chance = getattr(snapshot, "random_loss_chance", 0.0)
        self.data_sent = getattr(snapshot, "data_sent", 0)
        self.data_acked = getattr(snapshot, "data_acked", 0)
        self.data_dropped = getattr(snapshot, "data_dropped", 0)
        self.ack_packets_sent = getattr(snapshot, "ack_packets_sent", 0)
        self.ack_packets_received = getattr(snapshot, "ack_packets_received", 0)
        self.ack_dropped = getattr(snapshot, "ack_dropped", 0)
        self.unaccounted_data_packets = getattr(snapshot, "unaccounted_data_packets", 0)
        self._tracker = tracker


class LabApp:
    def __init__(self) -> None:
        self.cfg = SimConfig()
        self.view = PygameView(self.cfg.width, self.cfg.height)
        self.plot_recorder = PlotRecorder()
        self._record_button_was_down = False
        self.held_keys: set[int] = set()
        self.held_chars: set[str] = set()
        self.reset_all(full=True)

    def reset_all(self, full: bool = False) -> None:
        self.now = 0.0
        self.paused = False
        self.sender = Sender(self.cfg.initial_cwnd, self.cfg.initial_ssthresh, self.cfg.timeout_s)
        self.receiver = Receiver()
        self.link = BottleneckLink(self.cfg.queue_size_packets, self.cfg.bandwidth_pps, self.cfg.random_loss_chance)
        self.tracker = MetricsTracker()
        self.scenarios = ScenarioManager()
        self.plot_recorder.reset()

        self.reno = RenoController()
        self.cubic = CubicLikeController()
        self.bbr = BBRLikeController()
        self.controllers = {"reno": self.reno, "cubic": self.cubic, "bbr": self.bbr}

        self.auto_mode = False
        self.selector = DeterministicSelector(min_hold_acks=self.cfg.selector_hold_acks)
        self.ollama_selector = OllamaSelector(self.cfg, self.selector)
        self.ollama_selector.reset()
        self.use_ollama_mode = False
        self.cfg.enable_ollama = False

        self.active_key = "reno"
        self.active = self.controllers[self.active_key]
        self.selector_reason = "manual"

        self.forward_packets: list[TransitPacket] = []
        self.forward_to_receiver: list[TransitPacket] = []
        self.ack_packets: list[TransitPacket] = []
        self.propagating: list[tuple[int, float]] = []
        self.dropped_flashes: list[tuple[float, float, float]] = []
        self.data_packet_state: dict[int, str] = {}

        if full:
            self.cfg.enable_random_loss_scenario = False
            self.cfg.enable_dynamic_bandwidth_scenario = False
            self.cfg.random_loss_chance = 0.0
            self.cfg.bandwidth_pps = 14.0
            self.cfg.base_latency_s = 0.16
            self.cfg.queue_size_packets = 14

    def switch_controller(self, key: str, reason: str) -> None:
        if key not in self.controllers:
            return
        self.active_key = key
        self.active = self.controllers[key]
        self.selector_reason = reason

    def visible_leg_duration(self) -> float:
        # The simulation is educational, so visible packet travel needs to be
        # long enough for a room to see while still tracking the latency setting.
        return max(0.65, self.cfg.base_latency_s * 2.5)

    def mode_label(self) -> str:
        if self.use_ollama_mode:
            return "ollama"
        if self.auto_mode:
            return "deterministic-auto"
        return "manual"

    def toggle_plot_recording(self) -> None:
        if self.plot_recorder.is_recording:
            self.plot_recorder.stop()
        else:
            self.plot_recorder.start()

    def set_random_loss_chance(self, value: float) -> None:
        value = max(0.0, min(0.50, value))
        self.cfg.random_loss_chance = value
        self.cfg.enable_random_loss_scenario = value > 0.0
        self.link.random_loss_chance = value if self.cfg.enable_random_loss_scenario else 0.0

    def apply_continuous_controls(self, dt: float) -> None:
        # Held keys are tracked from KEYDOWN/KEYUP because get_pressed() can be
        # unreliable in some IDE-launched Pygame sessions.
        if pygame.K_UP in self.held_keys:
            self.link.bandwidth_pps = min(30.0, self.link.bandwidth_pps + 8.0 * dt)
        if pygame.K_DOWN in self.held_keys:
            self.link.bandwidth_pps = max(2.0, self.link.bandwidth_pps - 8.0 * dt)
        if pygame.K_LEFT in self.held_keys:
            self.cfg.base_latency_s = max(0.05, self.cfg.base_latency_s - 0.12 * dt)
        if pygame.K_RIGHT in self.held_keys:
            self.cfg.base_latency_s = min(0.60, self.cfg.base_latency_s + 0.12 * dt)
        if pygame.K_r in self.held_keys or "r" in self.held_chars:
            self.set_random_loss_chance(self.cfg.random_loss_chance + 0.10 * dt)
        if pygame.K_f in self.held_keys or "f" in self.held_chars:
            self.set_random_loss_chance(self.cfg.random_loss_chance - 0.10 * dt)

    def handle_events(self) -> bool:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if self.view.record_button_rect.collidepoint(event.pos):
                    self._record_button_was_down = True
                    self.toggle_plot_recording()
                elif self.view.reset_button_rect.collidepoint(event.pos):
                    self.reset_all(full=False)
                continue
            if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                self._record_button_was_down = False
                continue
            if event.type == pygame.KEYUP:
                self.held_keys.discard(event.key)
                char = getattr(event, "unicode", "").lower()
                if char:
                    self.held_chars.discard(char)
                if event.key == pygame.K_r:
                    self.held_chars.discard("r")
                elif event.key == pygame.K_f:
                    self.held_chars.discard("f")
                continue
            if event.type != pygame.KEYDOWN:
                continue
            self.held_keys.add(event.key)
            char = getattr(event, "unicode", "").lower()
            if char:
                self.held_chars.add(char)
            if event.key == pygame.K_r:
                self.held_chars.add("r")
            elif event.key == pygame.K_f:
                self.held_chars.add("f")
            if event.key in (pygame.K_q, pygame.K_ESCAPE):
                return False
            if event.key == pygame.K_SPACE:
                self.paused = not self.paused
            elif event.key in (pygame.K_BACKSPACE, pygame.K_DELETE, pygame.K_HOME):
                self.reset_all(full=False)
            elif event.key == pygame.K_p or getattr(event, "unicode", "").lower() == "p":
                self.toggle_plot_recording()
            elif event.key == pygame.K_1:
                self.auto_mode = False
                self.use_ollama_mode = False
                self.switch_controller("reno", "manual force")
            elif event.key == pygame.K_2:
                self.auto_mode = False
                self.use_ollama_mode = False
                self.switch_controller("cubic", "manual force")
            elif event.key == pygame.K_3:
                self.auto_mode = False
                self.use_ollama_mode = False
                self.switch_controller("bbr", "manual force")
            elif event.key == pygame.K_a:
                self.auto_mode = not self.auto_mode
                self.use_ollama_mode = False
            elif event.key == pygame.K_o:
                self.use_ollama_mode = not self.use_ollama_mode
                self.cfg.enable_ollama = self.use_ollama_mode
                self.auto_mode = False if self.use_ollama_mode else self.auto_mode
                if self.use_ollama_mode:
                    self.ollama_selector.last_reason = "Ollama enabled; waiting for ACK feedback"
                    self.ollama_selector.status = "enabled"
                else:
                    self.ollama_selector.reset()
            elif event.key == pygame.K_l:
                self.cfg.enable_random_loss_scenario = not self.cfg.enable_random_loss_scenario
                self.set_random_loss_chance(0.03 if self.cfg.enable_random_loss_scenario else 0.0)
            elif event.key == pygame.K_b:
                self.cfg.enable_dynamic_bandwidth_scenario = not self.cfg.enable_dynamic_bandwidth_scenario
        return True

    def send_data(self) -> None:
        budget = self.sender.send_budget()
        for _ in range(budget):
            packet_id = self.sender.state.next_packet_id
            self.sender.state.next_packet_id += 1
            self.sender.on_send(packet_id, self.now)
            self.tracker.on_data_sent()
            self.data_packet_state[packet_id] = "inflight"
            sx, sy = self.view.sender_pos
            qx, qy = self.view.queue_pos
            first_leg_duration = self.visible_leg_duration()
            self.forward_packets.append(
                TransitPacket(
                    packet_id=packet_id,
                    kind="data",
                    x=float(sx),
                    y=float(sy),
                    target_x=float(qx),
                    speed=float((qx - sx) / first_leg_duration),
                    start_t=self.now,
                    arrive_t=self.now + first_leg_duration,
                )
            )

    def update_transit(self, dt: float) -> None:
        qx, qy = self.view.queue_pos
        rx, ry = self.view.receiver_pos
        sx, sy = self.view.sender_pos

        new_forward = []
        for p in self.forward_packets:
            if p.arrive_t is not None and self.now >= p.arrive_t:
                event = self.link.enqueue(p.packet_id, self.now)
                if event.reason.startswith("drop"):
                    if event.reason == "drop_queue" and self.use_ollama_mode:
                        self.ollama_selector.force_next_query("queue overflow drop")
                    self.active.on_loss(self.sender.state, self.snapshot_no_adapter(), severe=False)
                    if self.data_packet_state.get(p.packet_id) == "inflight":
                        self.data_packet_state[p.packet_id] = "dropped"
                        self.tracker.on_data_drop()
                    self.dropped_flashes.append((qx - 20 + random.uniform(-14, 14), qy + random.uniform(-16, 16), 0.4))
                    self.sender.state.inflight.pop(p.packet_id, None)
                continue
            p.x = min(p.target_x, p.x + p.speed * dt)
            new_forward.append(p)
        self.forward_packets = new_forward

        for packet_id, exit_t in self.link.tick(dt, self.now):
            data_duration = self.visible_leg_duration()
            arrive_t = exit_t + data_duration
            self.propagating.append((packet_id, arrive_t))
            data_speed = (rx - qx) / data_duration
            self.forward_to_receiver.append(
                TransitPacket(
                    packet_id=packet_id,
                    kind="data",
                    x=float(qx),
                    y=float(qy),
                    target_x=float(rx),
                    speed=float(data_speed),
                    start_t=self.now,
                    arrive_t=arrive_t,
                )
            )

        keep_prop = []
        for packet_id, arrive_t in self.propagating:
            if self.now >= arrive_t:
                ack_for = self.receiver.receive_data(packet_id)
                original_send_t = self.sender.state.inflight.get(packet_id, self.now)
                ack_duration = self.visible_leg_duration()
                ack_speed = (rx - sx) / ack_duration
                self.ack_packets.append(
                    TransitPacket(
                        packet_id=ack_for,
                        kind="ack",
                        x=float(rx),
                        y=float(ry),
                        target_x=float(sx),
                        speed=float(ack_speed),
                        start_t=self.now,
                        ack_for=ack_for,
                        data_send_t=original_send_t,
                        arrive_t=self.now + ack_duration,
                    )
                )
                self.tracker.on_ack_packet_sent()
            else:
                keep_prop.append((packet_id, arrive_t))
        self.propagating = keep_prop

        keep_forward_rx = []
        for p in self.forward_to_receiver:
            p.x += p.speed * dt
            if p.arrive_t is not None and self.now >= p.arrive_t:
                continue
            keep_forward_rx.append(p)
        self.forward_to_receiver = keep_forward_rx

        new_acks = []
        for a in self.ack_packets:
            a.x -= a.speed * dt
            if a.arrive_t is not None and self.now >= a.arrive_t:
                ack_id = a.ack_for if a.ack_for is not None else a.packet_id
                self.tracker.on_ack_packet_received()
                send_t = a.data_send_t
                if send_t is None:
                    send_t = self.sender.state.inflight.get(ack_id)
                removed_send_t = self.sender.on_ack(ack_id)
                if send_t is None:
                    send_t = removed_send_t
                if send_t is not None and self.data_packet_state.get(ack_id) == "inflight":
                    self.data_packet_state[ack_id] = "acked"
                    rtt_sample = max(1e-3, self.now - send_t)
                    self.tracker.on_data_acked(self.now, rtt_sample)
                    self.active.on_ack(self.sender.state, self.snapshot_no_adapter())
                    self.plot_recorder.record(
                        self.snapshot_no_adapter(),
                        self.active.name,
                        self.mode_label(),
                        self.selector_reason,
                    )
            else:
                new_acks.append(a)
        self.ack_packets = new_acks

        for pid in self.sender.timed_out_packets(self.now):
            self.active.on_timeout(self.sender.state, self.snapshot_no_adapter())
            if self.data_packet_state.get(pid) == "inflight":
                self.data_packet_state[pid] = "dropped"
                self.tracker.on_data_drop()
            if pid in self.sender.state.inflight:
                del self.sender.state.inflight[pid]
            self.dropped_flashes.append((sx + 120, sy - 25, 0.4))

        self.dropped_flashes = [(x, y, max(0.0, t - dt)) for (x, y, t) in self.dropped_flashes if t > 0]

    def snapshot_no_adapter(self):
        unaccounted = self.tracker.data_sent - (
            self.tracker.data_acked + self.tracker.data_dropped + self.sender.inflight_count
        )
        return self.tracker.snapshot(
            now=self.now,
            cwnd=self.sender.state.cwnd,
            ssthresh=self.sender.state.ssthresh,
            inflight=self.sender.inflight_count,
            queue_ratio=self.link.occupancy_ratio,
            bandwidth_pps=self.link.bandwidth_pps,
            base_latency_s=self.cfg.base_latency_s,
            random_loss_chance=self.link.random_loss_chance,
            queue_occupancy_packets=self.link.occupancy,
            queue_capacity_packets=self.link.queue_size,
            unaccounted_data_packets=unaccounted,
        )

    def maybe_auto_select(self) -> None:
        snap = self.snapshot_no_adapter()
        if self.use_ollama_mode:
            key, reason = self.ollama_selector.choose(snap)
            self.switch_controller(key, reason)
            return
        if self.auto_mode:
            key, reason = self.selector.choose(snap)
            self.switch_controller(key, reason)

    def step(self, dt: float) -> None:
        self.now += dt
        self.scenarios.apply(dt, self.now, self.cfg, self.link, sudden_congestion_enabled=True)
        self.send_data()
        self.update_transit(dt)
        self.maybe_auto_select()

        self.tracker.push_timeseries(self.sender.state.cwnd, self.tracker.rtt_estimate, self.link.occupancy_ratio)

    def render(self) -> None:
        snap = self.snapshot_no_adapter()
        metrics = MetricsAdapter(snap, self.tracker)
        all_packets = self.forward_packets + self.forward_to_receiver + self.ack_packets
        mode = self.mode_label()

        self.view.draw(
            packets=all_packets,
            dropped_flashes=self.dropped_flashes,
            metrics=metrics,
            queue_size=self.link.queue_size,
            queue_occ=self.link.occupancy,
            algorithm_name=self.active.name,
            paused=self.paused,
            selector_mode=mode,
            selector_reason=self.selector_reason,
            recording_active=self.plot_recorder.is_recording,
            plot_status=self.plot_recorder.status_message,
            last_plot_path=self.plot_recorder.last_plot_path,
            ollama_status=self.ollama_selector.status,
            ollama_error=self.ollama_selector.last_error,
        )

    def run(self) -> None:
        running = True
        accumulator = 0.0
        dt = 1.0 / self.cfg.sim_hz
        while running:
            running = self.handle_events()
            frame_dt = self.view.clock.tick(self.cfg.fps) / 1000.0
            self.apply_continuous_controls(frame_dt)
            if not self.paused:
                accumulator += frame_dt
                while accumulator >= dt:
                    self.step(dt)
                    accumulator -= dt
            self.render()

        pygame.quit()


def main() -> None:
    app = LabApp()
    app.run()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pygame.quit()
        sys.exit(0)
