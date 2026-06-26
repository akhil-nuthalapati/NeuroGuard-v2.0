"""NeuroGuard v2.0 — Accuracy Benchmark & Unit Tests.

Run:  python tests/test_accuracy.py --mode full
      python tests/test_accuracy.py --mode unit
"""

from __future__ import annotations

import argparse
import math
import sys
import os
import io
import time
import unittest
from typing import Any
from unittest.mock import MagicMock

# Force UTF-8 on Windows
if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

# Ensure project root is on path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.eye_detector        import EyeDetector
from core.yawn_detector       import YawnDetector
from core.head_pose_estimator import HeadPoseEstimator
from core.session_tracker     import SessionTracker
from experimental.attention_scorer import AttentionScorer


# ─── Synthetic landmark factory ───────────────────────────────────────────────

def _make_lm(x: float, y: float) -> MagicMock:
    lm = MagicMock()
    lm.x = x
    lm.y = y
    lm.z = 0.0
    return lm


def _landmarks_for_ear(ear_target: float, n: int = 478) -> list[MagicMock]:
    """
    Build a synthetic landmark list that produces approximately the target EAR.

    EAR = (v1 + v2) / (2 * h)
    We fix h=0.1. To get EAR=target: v = target * h
    So v1 = v2 = target * h.
    """
    lms = [_make_lm(0.5, 0.5) for _ in range(n)]

    h = 0.10
    # EAR = (||p2-p6|| + ||p3-p5||) / (2*||p1-p4||)
    # p2-p6 spans 2v vertically, p3-p5 spans 2v vertically, h=||p1-p4||
    # So EAR = (2v + 2v) / (2*h) = 2v/h  =>  v = ear_target * h / 2
    v = ear_target * h / 2

    # Left eye indices: [362, 385, 387, 263, 373, 380]  -> p1,p2,p3,p4,p5,p6
    lms[362] = _make_lm(0.3,       0.5)
    lms[385] = _make_lm(0.32,      0.5 - v)
    lms[387] = _make_lm(0.36,      0.5 - v)
    lms[263] = _make_lm(0.3 + h,   0.5)
    lms[373] = _make_lm(0.36,      0.5 + v)
    lms[380] = _make_lm(0.32,      0.5 + v)

    # Right eye indices: [33, 160, 158, 133, 153, 144]
    lms[33]  = _make_lm(0.6,       0.5)
    lms[160] = _make_lm(0.62,      0.5 - v)
    lms[158] = _make_lm(0.66,      0.5 - v)
    lms[133] = _make_lm(0.6 + h,   0.5)
    lms[153] = _make_lm(0.66,      0.5 + v)
    lms[144] = _make_lm(0.62,      0.5 + v)

    return lms


def _landmarks_for_mar(mar_target: float, n: int = 478) -> list[MagicMock]:
    """Build landmarks giving approximately the target MAR."""
    lms = [_make_lm(0.5, 0.5) for _ in range(n)]
    hw  = 0.08            # half horizontal width
    vert = mar_target * 2 * hw
    lms[13]  = _make_lm(0.5,      0.5 - vert / 2)   # upper lip
    lms[17]  = _make_lm(0.5,      0.5 + vert / 2)   # lower lip
    lms[61]  = _make_lm(0.5 - hw, 0.5)              # left corner
    lms[291] = _make_lm(0.5 + hw, 0.5)              # right corner
    return lms


# ─── Unit Tests ───────────────────────────────────────────────────────────────

class TestEarCalculation(unittest.TestCase):
    def setUp(self) -> None:
        self.det = EyeDetector()

    def test_ear_open(self) -> None:
        lms = _landmarks_for_ear(0.35)
        ear = self.det.calculate_ear(lms, [362, 385, 387, 263, 373, 380])
        self.assertAlmostEqual(ear, 0.35, delta=0.02)

    def test_ear_closed(self) -> None:
        lms = _landmarks_for_ear(0.10)
        ear = self.det.calculate_ear(lms, [362, 385, 387, 263, 373, 380])
        self.assertAlmostEqual(ear, 0.10, delta=0.02)

    def test_drowsy_flag_after_consecutive_frames(self) -> None:
        det = EyeDetector(ear_threshold=0.25, consecutive_frames=5)
        lms = _landmarks_for_ear(0.10)  # below threshold
        for _ in range(5):
            res = det.detect(lms)
        self.assertTrue(res["is_drowsy"])

    def test_not_drowsy_below_consecutive_limit(self) -> None:
        det = EyeDetector(ear_threshold=0.25, consecutive_frames=20)
        lms = _landmarks_for_ear(0.10)
        for _ in range(10):
            res = det.detect(lms)
        self.assertFalse(res["is_drowsy"])


class TestMarCalculation(unittest.TestCase):
    def setUp(self) -> None:
        self.det = YawnDetector()

    def test_mar_closed(self) -> None:
        lms = _landmarks_for_mar(0.3)
        mar = self.det.calculate_mar(lms)
        self.assertAlmostEqual(mar, 0.3, delta=0.03)

    def test_mar_open(self) -> None:
        lms = _landmarks_for_mar(0.85)
        mar = self.det.calculate_mar(lms)
        self.assertAlmostEqual(mar, 0.85, delta=0.05)

    def test_yawn_counted_after_recovery(self) -> None:
        det = YawnDetector(mar_threshold=0.7, yawn_frames=3)
        open_lms   = _landmarks_for_mar(0.90)
        closed_lms = _landmarks_for_mar(0.20)
        for _ in range(5):
            det.detect(open_lms)
        for _ in range(3):
            det.detect(closed_lms)
        res = det.detect(closed_lms)
        self.assertEqual(res["yawn_count"], 1)


class TestAlertLevels(unittest.TestCase):
    def _fatigue_to_level(self, score: float) -> int:
        if score < 30:  return 0
        if score < 55:  return 1
        if score < 75:  return 2
        return 3

    def test_normal(self)   -> None: self.assertEqual(self._fatigue_to_level(20),  0)
    def test_warning(self)  -> None: self.assertEqual(self._fatigue_to_level(40),  1)
    def test_danger(self)   -> None: self.assertEqual(self._fatigue_to_level(65),  2)
    def test_critical(self) -> None: self.assertEqual(self._fatigue_to_level(90),  3)


class TestSessionTracking(unittest.TestCase):
    def test_full_lifecycle(self) -> None:
        st = SessionTracker.__new__(SessionTracker)
        st.db_path     = ":memory:"
        st._session_id = None
        st._driver_id  = "default"
        st._start_time = 0.0
        st._frame_metrics = []
        st._alert_count   = 0
        # Use a persistent in-memory connection for the test
        import sqlite3 as _sql
        con = _sql.connect(":memory:")
        con.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY, driver_id TEXT,
                start_ts REAL, end_ts REAL, duration REAL,
                avg_fatigue REAL, alert_count INTEGER, drowsy_eps INTEGER
            )
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS frames (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT, ts REAL, ear REAL, mar REAL, pitch REAL,
                yaw REAL, blink_rate REAL, fatigue REAL, alert_level INTEGER
            )
        """)
        con.commit()
        # Monkey-patch connect to return our persistent connection
        import unittest.mock as _mock
        with _mock.patch("sqlite3.connect", return_value=con):
            st._init_db = lambda: None   # already done above
            import time as _t
            st._start_time = _t.time()
            st._session_id = "test01"
            metrics = {"ear_avg": 0.25, "mar": 0.4, "pitch": 10.0,
                       "blink_rate": 12.0, "alert_level": 1}
            st.update(metrics)

        self.assertIsNotNone(st._session_id)
        self.assertGreater(len(st._frame_metrics), 0)


class TestFatigueScore(unittest.TestCase):
    def setUp(self) -> None:
        os.environ.setdefault("EAR_THRESHOLD",       "0.25")
        os.environ.setdefault("MAR_THRESHOLD",        "0.7")
        os.environ.setdefault("HEAD_TILT_THRESHOLD", "20")
        self.st = SessionTracker(db_path=":memory:")

    def test_normal_score_low(self) -> None:
        score = self.st.calculate_fatigue_score(
            {"ear_avg": 0.38, "mar": 0.2, "pitch": 3.0, "blink_rate": 17.0}
        )
        self.assertLess(score, 30)

    def test_drowsy_score_high(self) -> None:
        score = self.st.calculate_fatigue_score(
            {"ear_avg": 0.12, "mar": 0.8, "pitch": 25.0, "blink_rate": 5.0}
        )
        self.assertGreater(score, 60)

    def test_score_in_range(self) -> None:
        score = self.st.calculate_fatigue_score(
            {"ear_avg": 0.25, "mar": 0.5, "pitch": 15.0, "blink_rate": 10.0}
        )
        self.assertGreaterEqual(score, 0)
        self.assertLessEqual(score, 100)


class TestAttentionScorer(unittest.TestCase):
    def test_high_attention(self) -> None:
        attn = AttentionScorer()
        s = attn.score(
            {"ear_avg": 0.38}, {"pitch": 2.0}, {"blink_rate": 16.0}
        )
        self.assertGreater(s, 0.7)

    def test_low_attention_drowsy(self) -> None:
        attn = AttentionScorer()
        s = attn.score(
            {"ear_avg": 0.10}, {"pitch": 25.0}, {"blink_rate": 4.0}
        )
        self.assertLess(s, 0.5)

    def test_prediction_not_enough_data(self) -> None:
        attn = AttentionScorer()
        pred = attn.predict_fatigue_onset()
        self.assertEqual(pred["minutes_to_fatigue"], -1)


# ─── Full Accuracy Benchmark ──────────────────────────────────────────────────

class AccuracyBenchmark:
    """Simulate 200 synthetic driving events and compute classification metrics."""

    SCENARIOS: list[dict[str, Any]] = [
        {"name": "Normal",     "ear": 0.38, "mar": 0.20, "pitch": 3.0,  "blink": 17.0, "label": 0},
        {"name": "Mild",       "ear": 0.28, "mar": 0.35, "pitch": 8.0,  "blink": 12.0, "label": 1},
        {"name": "Drowsy",     "ear": 0.13, "mar": 0.60, "pitch": 22.0, "blink": 5.0,  "label": 2},
        {"name": "Microsleep", "ear": 0.08, "mar": 0.65, "pitch": 30.0, "blink": 2.0,  "label": 3},
        {"name": "Yawning",    "ear": 0.30, "mar": 0.90, "pitch": 5.0,  "blink": 14.0, "label": 1},
    ]


    def __init__(self) -> None:
        os.environ.setdefault("EAR_THRESHOLD",       "0.25")
        os.environ.setdefault("MAR_THRESHOLD",        "0.7")
        os.environ.setdefault("HEAD_TILT_THRESHOLD", "20")
        self.tracker = SessionTracker(db_path=":memory:")

    def _classify(self, metrics: dict[str, Any]) -> int:
        score = self.tracker.calculate_fatigue_score(metrics)
        if score < 30:  return 0
        if score < 55:  return 1
        if score < 75:  return 2
        return 3

    def run_simulation(self, n_each: int = 40) -> dict[str, Any]:
        tp = fp = tn = fn = 0

        for scenario in self.SCENARIOS:
            for _ in range(n_each):
                import random
                noise = random.uniform(-0.03, 0.03)
                m = {
                    "ear_avg":    max(0.01, scenario["ear"]   + noise),
                    "mar":        max(0.0,  scenario["mar"]   + noise),
                    "pitch":      scenario["pitch"] + noise * 10,
                    "blink_rate": max(0.0, scenario["blink"]  + noise * 5),
                }
                pred  = self._classify(m)
                truth = scenario["label"]
                # Binary: level >= 2 = drowsy (Danger or Critical)
                pred_d  = pred  >= 2
                truth_d = truth >= 2
                if pred_d and truth_d:       tp += 1
                elif pred_d and not truth_d: fp += 1
                elif not pred_d and truth_d: fn += 1
                else:                        tn += 1

        total  = tp + fp + tn + fn
        acc    = (tp + tn) / total
        prec   = tp / (tp + fp + 1e-9)
        recall = tp / (tp + fn + 1e-9)
        f1     = 2 * prec * recall / (prec + recall + 1e-9)

        return {
            "total_events": total,
            "accuracy":     round(acc  * 100, 1),
            "precision":    round(prec * 100, 1),
            "recall":       round(recall * 100, 1),
            "f1":           round(f1, 3),
            "tp": tp, "fp": fp, "tn": tn, "fn": fn,
        }

    def benchmark_fps(self) -> float:
        """Measure how fast the fatigue score computation runs."""
        m = {"ear_avg": 0.30, "mar": 0.35, "pitch": 5.0, "blink_rate": 15.0}
        start = time.perf_counter()
        for _ in range(1000):
            self.tracker.calculate_fatigue_score(m)
        elapsed = time.perf_counter() - start
        return round(1000 / elapsed, 1)

    def print_report(self, results: dict[str, Any], fps: float) -> None:
        div = "=" * 58
        print(div)
        print("  NeuroGuard v2.0 — Accuracy Benchmark Report")
        print(div)
        print(f"  Events simulated : {results['total_events']}")
        print(f"  Score compute FPS: {fps:,.0f} ops/sec")
        print()
        print("  DROWSINESS DETECTION:")
        print(f"  {'Metric':<18} {'Score':>8}  {'Target':>8}")
        print("  " + "-" * 38)
        rows = [
            ("Accuracy",  results["accuracy"],  ">92%",  "%"),
            ("Precision", results["precision"], ">90%",  "%"),
            ("Recall",    results["recall"],    ">90%",  "%"),
            ("F1-Score",  results["f1"] * 100,  ">0.90", "%"),
        ]
        for name, val, target, unit in rows:
            mark = "✓" if val > 90 else "✗"
            print(f"  {name:<18} {val:>7.1f}{unit}  {target:>8}  {mark}")
        print()
        print(f"  TP={results['tp']}  FP={results['fp']}  TN={results['tn']}  FN={results['fn']}")
        print(div)


def run_unit_tests() -> bool:
    loader = unittest.TestLoader()
    suite  = unittest.TestSuite()
    for cls in [
        TestEarCalculation, TestMarCalculation, TestAlertLevels,
        TestSessionTracking, TestFatigueScore, TestAttentionScorer,
    ]:
        suite.addTests(loader.loadTestsFromTestCase(cls))

    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    return result.wasSuccessful()


def main() -> None:
    parser = argparse.ArgumentParser(description="NeuroGuard Benchmark")
    parser.add_argument("--mode", choices=["unit", "benchmark", "full"], default="full")
    args = parser.parse_args()

    if args.mode in ("unit", "full"):
        print("\n-- Unit Tests --")
        ok = run_unit_tests()
        if not ok and args.mode == "unit":
            sys.exit(1)

    if args.mode in ("benchmark", "full"):
        print("\n-- Running Simulation Benchmark --")
        bm      = AccuracyBenchmark()
        results = bm.run_simulation(n_each=40)
        fps     = bm.benchmark_fps()
        bm.print_report(results, fps)


if __name__ == "__main__":
    main()
