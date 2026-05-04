import pygame

from ui.graph import RollingGraph


class PygameView:
    def __init__(self, width: int, height: int) -> None:
        pygame.init()
        self.screen = pygame.display.set_mode((width, height))
        pygame.display.set_caption("Visual TCP Congestion Control Lab")
        self.font = pygame.font.SysFont("consolas", 18)
        self.small_font = pygame.font.SysFont("consolas", 15)
        self.clock = pygame.time.Clock()

        self.left_panel_w = 320
        self.right_panel_w = 260
        self.right_panel_x = width - self.right_panel_w
        self.record_button_rect = pygame.Rect(self.right_panel_x + 22, 36, 176, 34)
        self.reset_button_rect = pygame.Rect(self.right_panel_x + 22, 78, 176, 30)
        sim_shift = self.left_panel_w

        # Keep simulation geometry unchanged relative to itself; shift the full
        # simulation area right to create a dedicated left text panel.
        self.sender_pos = (120 + sim_shift, 250)
        self.queue_pos = (560 + sim_shift, 230)
        self.receiver_pos = (1000 + sim_shift, 250)

        self.graph_cwnd = RollingGraph(pygame.Rect(40 + sim_shift, 500, 350, 220), (80, 215, 120), "cwnd")
        self.graph_rtt = RollingGraph(pygame.Rect(420 + sim_shift, 500, 350, 220), (80, 150, 240), "RTT")
        self.graph_q = RollingGraph(pygame.Rect(800 + sim_shift, 500, 350, 220), (230, 180, 70), "Queue")

    def draw(
        self,
        packets,
        dropped_flashes,
        metrics,
        queue_size,
        queue_occ,
        algorithm_name,
        paused,
        selector_mode,
        selector_reason,
        recording_active=False,
        plot_status="Plot Recording: OFF",
        last_plot_path=None,
        ollama_status="disabled",
        ollama_error="",
    ) -> None:
        screen = self.screen
        screen.fill((16, 20, 28))
        panel_rect = pygame.Rect(0, 0, self.left_panel_w, screen.get_height())
        right_panel_rect = pygame.Rect(self.right_panel_x, 0, self.right_panel_w, screen.get_height())
        pygame.draw.rect(screen, (22, 26, 35), panel_rect)
        pygame.draw.rect(screen, (22, 26, 35), right_panel_rect)
        pygame.draw.line(screen, (70, 78, 96), (self.left_panel_w, 0), (self.left_panel_w, screen.get_height()), 2)
        pygame.draw.line(screen, (70, 78, 96), (self.right_panel_x, 0), (self.right_panel_x, screen.get_height()), 2)

        button_label = "Stop & Plot" if recording_active else "Record Plot"
        button_color = (150, 46, 46) if recording_active else (50, 96, 138)
        pygame.draw.rect(screen, button_color, self.record_button_rect, border_radius=6)
        pygame.draw.rect(screen, (210, 220, 230), self.record_button_rect, 1, border_radius=6)
        screen.blit(self.font.render(button_label, True, (245, 245, 245)), (self.record_button_rect.x + 14, self.record_button_rect.y + 7))
        if recording_active:
            pygame.draw.circle(screen, (235, 50, 50), (self.right_panel_x + 214, 53), 6)
            screen.blit(self.small_font.render("REC", True, (255, 190, 190)), (self.right_panel_x + 224, 44))

        pygame.draw.rect(screen, (56, 63, 78), self.reset_button_rect, border_radius=6)
        pygame.draw.rect(screen, (185, 194, 205), self.reset_button_rect, 1, border_radius=6)
        screen.blit(self.small_font.render("Reset Sim", True, (242, 242, 242)), (self.reset_button_rect.x + 14, self.reset_button_rect.y + 7))

        pygame.draw.circle(screen, (68, 180, 255), self.sender_pos, 36)
        pygame.draw.circle(screen, (255, 178, 75), self.queue_pos, 44)
        pygame.draw.circle(screen, (92, 220, 120), self.receiver_pos, 36)

        screen.blit(self.font.render("Sender", True, (235, 235, 235)), (self.sender_pos[0] - 30, 300))
        screen.blit(self.font.render("Queue", True, (235, 235, 235)), (self.queue_pos[0] - 30, 300))
        screen.blit(self.font.render("Receiver", True, (235, 235, 235)), (self.receiver_pos[0] - 40, 300))

        sx, sy = self.sender_pos
        qx, qy = self.queue_pos
        rx, ry = self.receiver_pos
        pygame.draw.line(screen, (110, 110, 130), (sx + 40, sy), (qx - 44, sy), 3)
        pygame.draw.line(screen, (110, 110, 130), (qx + 44, sy), (rx - 36, sy), 3)

        q_bar = pygame.Rect(qx - 40, 340, 80, 140)
        pygame.draw.rect(screen, (45, 45, 55), q_bar)
        fill_h = int(q_bar.height * (queue_occ / max(1, queue_size)))
        fill = pygame.Rect(q_bar.x, q_bar.bottom - fill_h, q_bar.width, fill_h)
        pygame.draw.rect(screen, (255, 160, 70), fill)
        pygame.draw.rect(screen, (190, 190, 190), q_bar, 1)

        for p in packets:
            color = (90, 190, 255) if p.kind == "data" else (180, 255, 150)
            pygame.draw.circle(screen, color, (int(p.x), int(p.y)), 7)

        for fx, fy, ttl in dropped_flashes:
            alpha = max(0, min(255, int(255 * ttl / 0.4)))
            s = pygame.Surface((18, 18), pygame.SRCALPHA)
            pygame.draw.circle(s, (255, 60, 60, alpha), (9, 9), 8)
            screen.blit(s, (fx - 9, fy - 9))

        plot_status_line = "Plot Recording: ON" if recording_active else "Plot Recording: OFF"
        last_plot_line = ""
        if last_plot_path:
            last_plot_line = str(last_plot_path).replace("\\", "/")
        plot_lines = [plot_status_line]
        if last_plot_line:
            plot_lines.append("Last Plot:")
            plot_lines.extend(last_plot_line[i : i + 28] for i in range(0, len(last_plot_line), 28))
        elif plot_status != plot_status_line:
            plot_lines.append(plot_status)

        stats_lines = [
            "Visual TCP Lab",
            f"Algorithm: {algorithm_name}",
            f"Mode: {selector_mode}",
            f"Ollama: {ollama_status}",
            f"Ollama err: {ollama_error}" if ollama_error else "",
            f"Reason: {selector_reason}",
            f"cwnd: {metrics.cwnd:.2f}",
            f"ssthresh: {metrics.ssthresh:.2f}",
            f"in-flight: {metrics.inflight}",
            f"RTT est: {metrics.rtt_estimate:.3f}s",
            f"RTT trend: {getattr(metrics, 'rtt_trend', 'unknown')}",
            f"throughput: {metrics.throughput_pps:.2f} pkt/s",
            f"loss_rate (dropped/completed): {metrics.loss_rate:.2%}",
            f"queue: {queue_occ}/{queue_size} ({metrics.queue_occupancy_ratio:.0%})",
            f"queue trend: {getattr(metrics, 'queue_trend', 'unknown')}",
            f"bandwidth: {metrics.bandwidth_pps:.2f} pkt/s",
            f"base latency: {metrics.base_latency_s:.3f}s",
            f"random loss: {metrics.random_loss_chance:.2%}",
            f"ACK count: {metrics.ack_count}",
            f"data_sent: {getattr(metrics, 'data_sent', 0)}",
            f"data_acked: {getattr(metrics, 'data_acked', 0)}",
            f"data_dropped: {getattr(metrics, 'data_dropped', 0)}",
            f"ack_packets_sent: {getattr(metrics, 'ack_packets_sent', 0)}",
            f"ack_packets_received: {getattr(metrics, 'ack_packets_received', 0)}",
            f"ack_dropped: {getattr(metrics, 'ack_dropped', 0)}",
            f"packets_in_flight: {metrics.inflight}",
            f"unaccounted_data_packets: {getattr(metrics, 'unaccounted_data_packets', 0)}",
        ]
        y = 20
        for line in stats_lines:
            if not line:
                y += 8
                continue
            f = self.small_font if line.startswith("Ollama") else self.font
            screen.blit(f.render(line, True, (236, 236, 236)), (18, y))
            y += 24 if f == self.font else 20

        control_lines = [
            "Plot",
            *plot_lines,
            "",
            "Controls",
            "SPACE pause/resume",
            "Reset button / DELETE",
            "P record/stop plot",
            "1 Reno-like",
            "2 CUBIC-like",
            "3 BBR-like",
            "A auto selector",
            "O Ollama selector",
            "L random loss",
            "B dynamic bandwidth",
            "R/F random loss +/-",
            "UP/DOWN bandwidth",
            "LEFT/RIGHT latency",
            "Q/ESC quit",
        ]
        x = self.right_panel_x + 18
        y = 126
        for line in control_lines:
            if not line:
                y += 10
                continue
            f = self.font if line in ("Plot", "Controls") else self.small_font
            color = (245, 245, 245) if f == self.font else (224, 228, 232)
            screen.blit(f.render(line, True, color), (x, y))
            y += 26 if f == self.font else 22

        self.graph_cwnd.draw(screen, list(metrics._tracker.cwnd_hist), self.small_font)
        self.graph_rtt.draw(screen, list(metrics._tracker.rtt_hist), self.small_font)
        self.graph_q.draw(screen, list(metrics._tracker.queue_hist), self.small_font)

        if paused:
            tag = self.font.render("PAUSED", True, (255, 230, 120))
            screen.blit(tag, (self.queue_pos[0], 30))

        pygame.display.flip()
