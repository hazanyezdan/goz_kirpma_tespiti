"""Parametrelerin argparse ile değiştirilebildiğini doğrular."""

import argparse

from blink.config import DetectorConfig, add_detector_args, detector_config_from_args


def test_defaults_roundtrip():
    ap = argparse.ArgumentParser()
    add_detector_args(ap)
    assert detector_config_from_args(ap.parse_args([])) == DetectorConfig()


def test_override_from_cli():
    ap = argparse.ArgumentParser()
    add_detector_args(ap)
    cfg = detector_config_from_args(
        ap.parse_args(["--threshold-mode", "fixed", "--fixed-threshold", "0.18", "--consec-frames", "3"])
    )
    assert cfg.threshold_mode == "fixed"
    assert cfg.fixed_threshold == 0.18
    assert cfg.consec_frames == 3
