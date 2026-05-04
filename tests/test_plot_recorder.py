from sim.plot_recorder import PlotRecorder


class Snapshot:
    def __init__(self, cwnd, ack_count=1):
        self.cwnd = cwnd
        self.rtt_estimate = 0.2
        self.throughput_pps = 5.0
        self.loss_rate = 0.0
        self.queue_occupancy_ratio = 0.25
        self.ack_count = ack_count


def test_plot_recorder_records_ack_rounds_only_when_active():
    recorder = PlotRecorder()
    recorder.record(Snapshot(3.0), "Reno-like", "manual")
    assert recorder.points == []

    recorder.start()
    recorder.record(Snapshot(3.5, ack_count=10), "Reno-like", "manual")
    recorder.record(Snapshot(4.0, ack_count=11), "Reno-like", "manual")

    assert [p.transmission_round for p in recorder.points] == [1, 2]
    assert [p.cwnd for p in recorder.points] == [3.5, 4.0]


def test_plot_recorder_detects_algorithm_changes():
    recorder = PlotRecorder()
    recorder.start()

    recorder.record(Snapshot(3.5), "Reno-like", "manual")
    recorder.record(Snapshot(5.0), "CUBIC-like", "manual", "manual force")
    recorder.record(Snapshot(4.5), "BBR-like", "deterministic-auto", "high loss but no queue growth")

    assert len(recorder.algorithm_changes) == 2
    assert recorder.algorithm_changes[0].transmission_round == 2
    assert recorder.algorithm_changes[0].old_algorithm == "Reno-like"
    assert recorder.algorithm_changes[0].new_algorithm == "CUBIC-like"
    assert recorder.algorithm_changes[1].transmission_round == 3


def test_plot_recorder_does_not_plot_with_too_few_points():
    recorder = PlotRecorder()
    recorder.start()
    recorder.record(Snapshot(3.5), "Reno-like", "manual")

    assert recorder.stop() is None
    assert recorder.status_message == "Not enough data to plot."
