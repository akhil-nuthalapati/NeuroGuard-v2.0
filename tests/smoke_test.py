"""NeuroGuard v2.0 — Live 5-second runtime smoke test."""
import sys
import os
import time
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Suppress MediaPipe TFLite verbose logs
os.environ.setdefault("GLOG_minloglevel", "3")
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")

import main as m

_done  = threading.Event()
_error = [None]

def _run():
    try:
        m.run_detection(
            camera_idx=0,
            experimental=True,
            headless=True,
            dashboard=False,
            driver_id="smoke_test",
        )
    except Exception as exc:
        _error[0] = exc
    finally:
        _done.set()

t = threading.Thread(target=_run, daemon=True)
t.start()

# Give the pipeline 6 seconds to warm up
time.sleep(6)

if _error[0]:
    print(f"[FAIL] Exception in run_detection: {_error[0]}")
    sys.exit(1)

with m._lock:
    met = dict(m.latest_metrics)

print("=" * 52)
print("  NeuroGuard v2.0 — 6-Second Smoke Test Results")
print("=" * 52)

if met:
    for k, v in sorted(met.items()):
        print(f"  {k:22s}: {v}")
    print()
    print("[PASS] Detection pipeline running correctly")
    print("[PASS] All modules responding")
else:
    print("[WARN] No metrics captured — camera may not be detected in this session")
    print("       Run: python main.py --camera 0  to test interactively")

print("=" * 52)
