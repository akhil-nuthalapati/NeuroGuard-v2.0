"""NeuroGuard v2.0 — Main Application Entry Point (MediaPipe Tasks API)."""

from __future__ import annotations

import argparse
import io
import os
import sys
import time
import threading
import urllib.request
from typing import Any


import cv2
import mediapipe as mp
import numpy as np
from dotenv import load_dotenv

from core.eye_detector         import EyeDetector
from core.yawn_detector        import YawnDetector
from core.head_pose_estimator  import HeadPoseEstimator
from core.alert_manager        import AlertManager
from core.session_tracker      import SessionTracker

load_dotenv()

# ── MediaPipe Tasks API shortcuts ────────────────────────────────────────────
BaseOptions        = mp.tasks.BaseOptions
FaceLandmarker     = mp.tasks.vision.FaceLandmarker
FaceLandmarkerOpts = mp.tasks.vision.FaceLandmarkerOptions
RunningMode        = mp.tasks.vision.RunningMode

MODEL_URL  = ("https://storage.googleapis.com/mediapipe-models/"
              "face_landmarker/face_landmarker/float16/latest/face_landmarker.task")
MODEL_PATH = os.path.join("models", "face_landmarker.task")

# ── Shared state for Flask dashboard ─────────────────────────────────────────
latest_metrics: dict[str, Any] = {}
latest_frame:   bytes           = b""
_lock = threading.Lock()
_sess = None  # exposed for app.py /api/session


def _ensure_model() -> str:
    """Download the FaceLandmarker model if not already present."""
    os.makedirs("models", exist_ok=True)
    if not os.path.exists(MODEL_PATH):
        print("Downloading FaceLandmarker model (~25 MB)...")
        urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)
    return MODEL_PATH


def _fatigue_to_level(score: float) -> int:
    if score < 30:  return 0
    if score < 55:  return 1
    if score < 75:  return 2
    return 3


# ── Main detection loop ───────────────────────────────────────────────────────
def run_detection(
    camera_idx:   int  = 0,
    driver_id:    str  = "default",
    experimental: bool = True,
    headless:     bool = False,
    dashboard:    bool = False,
) -> None:
    """
    Main detection loop.
    Press 'q' to quit, 's' for snapshot, 'r' for report.
    """
    global latest_metrics, latest_frame

    # ── Config ──
    ear_thr    = float(os.getenv("EAR_THRESHOLD",       "0.25"))
    mar_thr    = float(os.getenv("MAR_THRESHOLD",        "0.7"))
    con_frames = int  (os.getenv("CONSECUTIVE_FRAMES",  "20"))
    yawn_fr    = int  (os.getenv("YAWN_FRAMES",         "15"))
    head_thr   = float(os.getenv("HEAD_TILT_THRESHOLD", "20"))
    cooldown   = float(os.getenv("ALERT_COOLDOWN",       "5"))
    volume     = float(os.getenv("ALARM_VOLUME",          "0.8"))
    blink_win  = float(os.getenv("BLINK_RATE_WINDOW",   "60"))

    # ── Modules ──
    eye   = EyeDetector(ear_thr,  con_frames)
    yawn  = YawnDetector(mar_thr, yawn_fr)
    head  = HeadPoseEstimator(head_thr)
    alert = AlertManager(volume,  cooldown)
    sess  = SessionTracker()
    sess.start_session(driver_id)

    global _sess
    _sess = sess

    if experimental:
        from experimental.attention_scorer import AttentionScorer
        from experimental.gaze_tracker     import GazeTracker
        attn = AttentionScorer()
        gaze = GazeTracker()
    else:
        attn = gaze = None

    # ── MediaPipe FaceLandmarker (new Tasks API) ──
    model_path = _ensure_model()
    options = FaceLandmarkerOpts(
        base_options=BaseOptions(model_asset_path=model_path),
        running_mode=RunningMode.IMAGE,
        num_faces=1,
        output_face_blendshapes=False,
        output_facial_transformation_matrixes=False,
        min_face_detection_confidence=0.5,
        min_face_presence_confidence=0.5,
        min_tracking_confidence=0.5,
    )

    # ── Camera ──
    cap = cv2.VideoCapture(camera_idx)
    if not cap.isOpened():
        print(f"Cannot open camera index {camera_idx}. Try --camera 1")
        return

    cap.set(cv2.CAP_PROP_FRAME_WIDTH,  640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

    print(f"Session started | driver={driver_id} | experimental={experimental}")
    print("Controls: q=quit  s=snapshot  r=report")

    fps_counter = 0
    fps_val     = 0
    fps_start   = time.time()

    try:
        with FaceLandmarker.create_from_options(options) as landmarker:
            while True:
                ret, frame = cap.read()
                if not ret:
                    time.sleep(0.05)
                    continue

                frame = cv2.flip(frame, 1)

                # Convert BGR → RGB → MediaPipe Image
                rgb      = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                result   = landmarker.detect(mp_image)

                metrics: dict[str, Any] = {
                    "ear_avg": 0.3, "mar": 0.3, "pitch": 0.0, "yaw": 0.0, "roll": 0.0,
                    "blink_rate": 15.0, "blink_count": 0, "yawn_count": 0,
                    "fatigue_score": 0.0, "alert_level": 0,
                    "session_time": time.time() - sess._start_time,
                    "session_id": sess._session_id,
                    "fps": fps_val,
                }

                if result.face_landmarks:
                    # result.face_landmarks[0] is a list of NormalizedLandmark objects
                    lm = result.face_landmarks[0]

                    eye_res    = eye.detect(lm)
                    yawn_res   = yawn.detect(lm)
                    head_res   = head.estimate(frame, lm)
                    blink_rate = eye.get_blink_rate(blink_win)

                    metrics.update({
                        "ear_avg":     eye_res["ear_avg"],
                        "mar":         yawn_res["mar"],
                        "pitch":       head_res["pitch"],
                        "yaw":         head_res["yaw"],
                        "roll":        head_res["roll"],
                        "blink_rate":  blink_rate,
                        "blink_count": eye_res["blink_count"],
                        "yawn_count":  yawn_res["yawn_count"],
                        "is_drowsy":   eye_res["is_drowsy"],
                        "is_yawning":  yawn_res["is_yawning"],
                        "is_nodding":  head_res["is_nodding"],
                    })

                    if experimental and attn and gaze:
                        attention  = attn.score(eye_res, head_res, {"blink_rate": blink_rate})
                        gaze_res   = gaze.estimate_gaze(lm)
                        distracted = gaze.detect_distraction()
                        prediction = attn.predict_fatigue_onset()
                        metrics.update({
                            "attention":          attention,
                            "gaze_x":             gaze_res["gaze_x"],
                            "gaze_y":             gaze_res["gaze_y"],
                            "is_distracted":      distracted,
                            "minutes_to_fatigue": prediction["minutes_to_fatigue"],
                            "confidence":         prediction["confidence"],
                            "recommendation":     prediction["recommendation"],
                        })

                    fatigue = sess.calculate_fatigue_score(metrics)
                    level   = _fatigue_to_level(fatigue)

                    if head.detect_microsleep():
                        level = max(level, 2)

                    # ── New danger / warning conditions ───────────────────────
                    ear_danger     = eye_res["is_ear_danger"]       # EAR below thr ≥3s
                    yawn_warning   = yawn_res["is_frequent_yawning"] # ≥4 yawns/min
                    tilt_danger    = head_res["is_tilt_danger"]      # extreme tilt ≥5s
                    fatigue_danger = fatigue >= 50.0                 # overall score ≥50%

                    # Escalate alert level based on new conditions
                    if ear_danger or tilt_danger or fatigue_danger:
                        level = max(level, 2)  # DANGER
                    if yawn_warning:
                        level = max(level, 1)  # WARNING

                    metrics["fatigue_score"]   = fatigue
                    metrics["alert_level"]     = level

                    # Per-condition enriched metrics (auto-forwarded to Flask)
                    metrics["ear_danger"]       = ear_danger
                    metrics["yawn_warning"]     = yawn_warning
                    metrics["tilt_danger"]      = tilt_danger
                    metrics["fatigue_danger"]   = fatigue_danger
                    metrics["eye_closed_secs"]  = eye_res["eye_closed_secs"]
                    metrics["tilt_secs"]        = head_res["tilt_secs"]
                    metrics["yawn_rate_min"]    = yawn_res["yawn_rate_min"]

                    # ── Fire named-trigger sounds (independent cooldowns) ─────
                    if ear_danger:
                        alert.trigger_danger("ear_sustained")
                    if tilt_danger:
                        alert.trigger_danger("tilt_sustained")
                    if fatigue_danger:
                        alert.trigger_danger("fatigue_threshold")
                    if yawn_warning:
                        alert.trigger_warning("yawn_rate")

                    # Legacy level-based trigger (handles standard drowsiness)
                    alert.trigger(level, metrics)
                    sess.update(metrics)
                    frame = alert.draw_overlay(frame, level, metrics)

                # FPS counter
                fps_counter += 1
                if time.time() - fps_start >= 1.0:
                    fps_val      = fps_counter
                    fps_counter  = 0
                    fps_start    = time.time()
                    metrics["fps"] = fps_val

                # Thread-safe shared state
                with _lock:
                    latest_metrics = dict(metrics)
                    if dashboard:
                        _, buf = cv2.imencode(".jpg", frame,
                                              [cv2.IMWRITE_JPEG_QUALITY, 70])
                        latest_frame = buf.tobytes()

                if not headless:
                    cv2.imshow("NeuroGuard v2.0", frame)
                    key = cv2.waitKey(1) & 0xFF
                    if key == ord("q"):
                        break
                    if key == ord("s"):
                        snap = os.path.join("reports", f"snap_{int(time.time())}.jpg")
                        cv2.imwrite(snap, frame)
                        print(f"Snapshot saved: {snap}")
                    if key == ord("r"):
                        path = sess.generate_report()
                        if path:
                            print(f"Report saved: {path}")
                else:
                    time.sleep(0.01)

    except KeyboardInterrupt:
        pass
    finally:
        cap.release()
        if not headless:
            cv2.destroyAllWindows()
        summary = sess.end_session()
        if summary:
            print("\nSession Summary:")
            for k, v in summary.items():
                print(f"  {k}: {v}")
            rpt = sess.generate_report()
            if rpt:
                print(f"  Report: {rpt}")


# ── CLI ────────────────────────────────────────────────────────────────────────
def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="NeuroGuard v2.0")
    p.add_argument("--camera",       type=int,  default=int(os.getenv("CAMERA_INDEX", "0")))
    p.add_argument("--driver",       type=str,  default="default")
    p.add_argument("--experimental", type=lambda x: x.lower() != "false", default=True)
    p.add_argument("--dashboard",    type=lambda x: x.lower() != "false", default=False)
    p.add_argument("--headless",     type=lambda x: x.lower() != "false", default=False)
    return p.parse_args()


if __name__ == "__main__":
    # Force UTF-8 output on Windows when running directly
    if sys.platform == "win32" and hasattr(sys.stdout, "buffer"):
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")
    args = parse_args()
    run_detection(
        camera_idx=args.camera,
        driver_id=args.driver,
        experimental=args.experimental,
        headless=args.headless,
        dashboard=args.dashboard,
    )
