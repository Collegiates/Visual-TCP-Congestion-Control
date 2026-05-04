import json
import threading

import requests


class OllamaSelector:
    def __init__(self, config, fallback_selector) -> None:
        self.config = config
        self.fallback_selector = fallback_selector
        self.last_query_ack = -10_000
        self.last_choice = "reno"
        self.last_reason = "Ollama idle"
        self.status = "disabled"
        self.last_error = ""
        self._pending = False
        self._has_ollama_choice = False
        self._lock = threading.Lock()

    def reset(self) -> None:
        with self._lock:
            self.last_query_ack = -10_000
            self.last_choice = "reno"
            self.last_reason = "Ollama idle"
            self.status = "disabled"
            self.last_error = ""
            self._pending = False
            self._has_ollama_choice = False

    def should_query(self, ack_count: int) -> bool:
        return ack_count - self.last_query_ack >= self.config.ollama_interval_acks

    def force_next_query(self, reason: str) -> None:
        with self._lock:
            if self._pending:
                return
            self.last_query_ack = -10_000
            self.status = "queued"
            self.last_reason = f"Ollama queued: {reason}"

    def choose(self, metrics) -> tuple[str, str]:
        fallback_choice, fallback_reason = self.fallback_selector.choose(metrics)
        if not self.config.enable_ollama:
            with self._lock:
                self.status = "disabled"
                self.last_choice = fallback_choice
                self.last_reason = f"deterministic: {fallback_reason}"
            return fallback_choice, fallback_reason

        with self._lock:
            if self._pending:
                return self.last_choice, self.last_reason

            if self.should_query(metrics.ack_count):
                self.last_query_ack = metrics.ack_count
                self._pending = True
                self.status = "querying"
                self.last_reason = "Ollama query in progress"
                summary = self._summary(metrics, fallback_choice, fallback_reason)
                thread = threading.Thread(
                    target=self._query_worker,
                    args=(summary, fallback_choice, fallback_reason),
                    daemon=True,
                )
                thread.start()

            if self._has_ollama_choice:
                return self.last_choice, self.last_reason

            self.last_choice = fallback_choice
            self.last_reason = f"waiting for Ollama; deterministic: {fallback_reason}"
            return self.last_choice, self.last_reason

    def _summary(self, metrics, fallback_choice: str, fallback_reason: str) -> dict:
        queue_capacity = getattr(metrics, "queue_capacity_packets", 0)
        queue_occupancy = getattr(metrics, "queue_occupancy_packets", 0)
        return {
            "loss_rate": round(metrics.loss_rate, 4),
            "rtt_estimate_seconds": round(metrics.rtt_estimate, 4),
            "rtt_trend": getattr(metrics, "rtt_trend", "unknown"),
            "rtt_trend_delta_seconds": round(getattr(metrics, "rtt_trend_delta", 0.0), 4),
            "base_latency_seconds": round(metrics.base_latency_s, 4),
            "queue_occupancy_ratio": round(metrics.queue_occupancy_ratio, 4),
            "queue_trend": getattr(metrics, "queue_trend", "unknown"),
            "queue_trend_delta": round(getattr(metrics, "queue_trend_delta", 0.0), 4),
            "queue_occupancy_packets": queue_occupancy,
            "queue_capacity_packets": queue_capacity,
            "queue_free_packets": max(0, queue_capacity - queue_occupancy),
            "throughput_packets_per_second": round(metrics.throughput_pps, 4),
            "bandwidth_packets_per_second": round(metrics.bandwidth_pps, 4),
            "throughput_to_bandwidth_ratio": round(metrics.throughput_pps / max(metrics.bandwidth_pps, 0.001), 4),
            "cwnd": round(metrics.cwnd, 3),
            "ssthresh": round(metrics.ssthresh, 3),
            "packets_in_flight": metrics.inflight,
            "ack_count": metrics.ack_count,
            "deterministic_recommendation": fallback_choice,
            "deterministic_reason": fallback_reason,
        }

    def _query_worker(self, summary: dict, fallback_choice: str, fallback_reason: str) -> None:
        prompt = (
            "You are a meta-controller for a simplified educational TCP congestion-control simulator. "
            "You only choose an existing controller; you do not directly set cwnd. "
            "Choose exactly one strategy from reno, cubic, or bbr using these rules. "
            "Choose cubic when loss_rate < 0.03, queue_occupancy_ratio < 0.50, "
            "throughput_to_bandwidth_ratio < 0.75, and rtt_trend is stable or falling. "
            "A high absolute RTT is not enough to choose reno if rtt_trend is stable or falling. "
            "Choose reno when queue_occupancy_ratio > 0.65 and rtt_trend or queue_trend is rising. "
            "Choose bbr when loss_rate > 0.08, queue_occupancy_ratio < 0.60, and rtt_trend is not rising. "
            "If deterministic_recommendation is cubic and the metrics are stable, prefer cubic over reno. "
            "The choice value must be one single word. Do not return reno|cubic|bbr or multiple choices. "
            "Return strict JSON only, with this schema: "
            '{"choice":"reno|cubic|bbr","reason":"short reason under 80 characters"}. '
            f"Metrics JSON: {json.dumps(summary, separators=(',', ':'))}"
        )

        try:
            response = requests.post(
                self.config.ollama_url,
                json={
                    "model": self.config.ollama_model,
                    "prompt": prompt,
                    "stream": False,
                    "format": "json",
                    "options": {"temperature": 0},
                },
                timeout=self.config.ollama_timeout_s,
            )
            response.raise_for_status()
            data = response.json()
            raw = data.get("response", "").strip()
            parsed = self._parse_json_response(raw)
            choice = self._normalize_choice(parsed.get("choice", ""), fallback_choice)
            reason = str(parsed.get("reason", "no reason")).strip()
            choice, guard_reason = self._apply_guardrails(choice, summary, fallback_choice, fallback_reason)
            if not reason:
                reason = "valid Ollama choice"
            if guard_reason:
                reason = guard_reason
            reason = reason[:100]

            with self._lock:
                self.last_choice = choice
                self.last_reason = f"ollama: {reason}"
                self.status = "guarded" if guard_reason else "ready"
                self.last_error = ""
                self._pending = False
                self._has_ollama_choice = True
        except Exception as exc:
            with self._lock:
                self.last_choice = fallback_choice
                self.last_reason = f"ollama fallback: {fallback_reason}"
                self.status = "fallback"
                self.last_error = str(exc)[:120]
                self._pending = False
                self._has_ollama_choice = False

    @staticmethod
    def _parse_json_response(raw: str) -> dict:
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            start = raw.find("{")
            end = raw.rfind("}")
            if start == -1 or end == -1 or end <= start:
                raise
            return json.loads(raw[start : end + 1])

    @staticmethod
    def _normalize_choice(raw_choice, fallback_choice: str) -> str:
        choice = str(raw_choice).strip().lower()
        valid = {"reno", "cubic", "bbr"}
        if choice in valid:
            return choice
        if fallback_choice in valid and fallback_choice in choice:
            return fallback_choice
        contained = [item for item in valid if item in choice]
        if len(contained) == 1:
            return contained[0]
        raise ValueError(f"invalid choice: {choice!r}")

    @staticmethod
    def _apply_guardrails(choice: str, summary: dict, fallback_choice: str, fallback_reason: str) -> tuple[str, str | None]:
        loss = summary["loss_rate"]
        queue_ratio = summary["queue_occupancy_ratio"]
        throughput_ratio = summary["throughput_to_bandwidth_ratio"]
        rtt_trend = summary.get("rtt_trend", "unknown")
        queue_trend = summary.get("queue_trend", "unknown")

        rtt_stable_or_falling = rtt_trend in {"stable", "falling"}
        stable_headroom = loss < 0.03 and queue_ratio < 0.50 and throughput_ratio < 0.75 and rtt_stable_or_falling
        bbr_allowed = loss > 0.08 and queue_ratio < 0.60 and rtt_trend != "rising"
        reno_needed = queue_ratio > 0.65 and (rtt_trend == "rising" or queue_trend == "rising")

        if choice == "bbr" and not bbr_allowed:
            return fallback_choice, f"guardrail: BBR needs high non-congestion loss; {fallback_reason}"
        if choice == "reno" and not reno_needed and stable_headroom and fallback_choice == "cubic":
            return "cubic", "guardrail: high RTT is stable; CUBIC can probe"
        if choice == "reno" and stable_headroom and fallback_choice == "cubic":
            return "cubic", "guardrail: stable headroom favors CUBIC"
        return choice, None
