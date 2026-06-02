"""Tests for ExporterMetrics."""

from nanobot.tracing.exporters.metrics import ExporterMetrics


class TestExporterMetrics:
    def test_snapshot_when_no_events(self):
        m = ExporterMetrics()
        snap = m.snapshot()
        assert snap["success_count"] == 0
        assert snap["failure_count"] == 0
        assert snap["success_rate"] == 0.0
        assert snap["avg_latency_ms"] == 0.0

    def test_snapshot_after_success(self):
        m = ExporterMetrics()
        m.record_success(12.5)
        snap = m.snapshot()
        assert snap["success_count"] == 1
        assert snap["failure_count"] == 0
        assert snap["success_rate"] == 100.0
        assert snap["avg_latency_ms"] == 12.5
        assert snap["last_latency_ms"] == 12.5

    def test_snapshot_after_mixed_events(self):
        m = ExporterMetrics()
        m.record_success(10.0)
        m.record_success(20.0)
        m.record_failure("timeout")
        m.record_failure("conn refused")
        snap = m.snapshot()
        assert snap["success_count"] == 2
        assert snap["failure_count"] == 2
        assert snap["success_rate"] == 50.0
        assert snap["avg_latency_ms"] == 15.0

    def test_snapshot_after_failure_only(self):
        m = ExporterMetrics()
        m.record_failure("oops")
        snap = m.snapshot()
        assert snap["success_count"] == 0
        assert snap["failure_count"] == 1
        assert snap["success_rate"] == 0.0
        assert snap["avg_latency_ms"] == 0.0
        assert snap["last_error"] == "oops"

    def test_record_failure_updates_last_error(self):
        m = ExporterMetrics()
        m.record_failure("err1")
        assert m.last_error == "err1"
        m.record_failure("err2")
        assert m.last_error == "err2"
