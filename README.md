# Visual TCP Congestion Control Lab

A simplified, visual TCP congestion-control simulator for classroom demos.

This project shows sender -> bottleneck queue -> receiver behavior with live packet/ACK animation, congestion-window dynamics, and an AI/meta-controller that chooses between Reno-like, CUBIC-like, and BBR-like strategies.

## Why this exists

This demo is inspired by "A Deep Reinforcement Learning Perspective on Internet Congestion Control," but intentionally simplified for education:

- No real sockets
- No real TCP packet formats
- No ns-3 or Mininet
- No full protocol stack

The goal is to make congestion-control behavior understandable in under a minute of watching the simulation.

## AI/ML relation

The project demonstrates a practical ML-inspired architecture:

- Core control algorithms (Reno-like, CUBIC-like, BBR-like)
- A deterministic meta-selector that chooses among them from metrics
- Optional Ollama-backed selector that suggests `reno|cubic|bbr`

This is safer than letting an LLM set `cwnd` every frame: the LLM only selects a strategy occasionally, and hard fallbacks remain in place.

## Run

```bash
pip install -r requirements.txt
python main.py
```

Run from inside the `visual_tcp_lab` directory.

## Controls

- `SPACE`: pause/resume
- Click `Reset Sim`, or press `BACKSPACE`, `DELETE`, or `HOME`: reset simulation
- `1`: force Reno-like
- `2`: force CUBIC-like
- `3`: force BBR-like
- `A`: toggle deterministic auto-selector
- `O`: toggle Ollama selector (`llama3.2` through local Ollama)
- `L`: toggle random loss scenario
- `B`: toggle dynamic bandwidth scenario
- `P`: start/stop CWND plot recording
- Hold `R/F`: increase/decrease random loss rate
- Hold `UP/DOWN`: increase/decrease bandwidth
- Hold `LEFT/RIGHT`: decrease/increase base latency
- `Q` or `ESC`: quit

## Strategies in this simulator

- Reno-like:
  - slow start then congestion avoidance
  - reacts strongly to loss (multiplicative decrease)
- CUBIC-like (simplified):
  - less harsh backoff after loss
  - more aggressive growth away from prior max
- BBR-like (simplified):
  - estimates bandwidth and minimum RTT
  - sets cwnd near a BDP-style target

## Metrics shown

- Selected algorithm
- `cwnd`
- `ssthresh`
- packets in flight
- RTT estimate
- throughput estimate
- loss rate estimate
- queue occupancy
- bandwidth
- base latency
- random loss chance
- ACK count

Also includes rolling graphs for `cwnd`, RTT, and queue occupancy.

## Saved CWND Plots

Use the sidebar `Record Plot` button or press `P` to start recording. Press `P` again, or click `Stop & Plot`, to save a Matplotlib PNG under `plots/`.

The saved plot is separate from the live Pygame graphs. It records one point per ACK feedback round, using transmission round on the x-axis and CWND on the y-axis. Algorithm regions are shaded, and switches such as Reno-like -> CUBIC-like are marked with dashed vertical lines.

If fewer than two ACK feedback rounds were recorded, no PNG is generated and the UI shows `Not enough data to plot.`

## Ollama Selector

Ollama integration is disabled by default and can be toggled at runtime with `O`.

When enabled, the app queries local Ollama at `http://127.0.0.1:11434/api/generate` using `llama3.2`. The query runs in a background thread every 50 ACK feedback events, plus immediately after a queue-overflow data drop. While waiting for a response, the deterministic selector remains the fallback.

The prompt asks for strict JSON:

```json
{"choice": "reno|cubic|bbr", "reason": "short reason"}
```

The sidebar shows `Ollama: querying`, `ready`, `guarded`, or `fallback`. If Ollama fails, times out, returns invalid JSON, or suggests an unsafe mismatch such as BBR with no loss, the app automatically falls back to deterministic selection.

## Scenarios

- Stable link (default)
- Random non-congestion loss
- Small-queue pressure effects (configurable queue)
- Dynamic bandwidth changes
- Sudden congestion event

## Limitations

- Not a full TCP implementation
- Duplicate-ACK and timeout behavior are heuristic
- Link model is intentionally simplified
- Results are educational, not research-grade benchmarking

## Future work

- Better queue disciplines (RED/CoDel-like toy models)
- Better visualization of retransmissions
- Trace export for offline analysis
- Optional policy-learning experiments around selector decisions
