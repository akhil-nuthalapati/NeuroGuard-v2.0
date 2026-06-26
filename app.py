"""NeuroGuard v2.0 — Flask Web Dashboard with SocketIO real-time streaming."""

from __future__ import annotations

import os
import threading

from flask import Flask, Response, jsonify, render_template, send_file, request
from flask_socketio import SocketIO

from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
app.config["SECRET_KEY"] = "neuroguard-secret"
socketio = SocketIO(app, cors_allowed_origins="*", async_mode="threading")

# Import shared state from main.py (set at runtime)
import main as _main


# ─── Routes ──────────────────────────────────────────────────────────────────

@app.route("/")
def index() -> str:
    """Render the dashboard HTML."""
    return render_template("dashboard.html")

@app.route("/debug_error", methods=["POST"])
def debug_error():
    print("BROWSER ERROR:", request.json)
    return jsonify({"status": "ok"})


@app.route("/api/metrics")
def api_metrics():
    """Return latest sensor metrics as JSON."""
    with _main._lock:
        data = dict(_main.latest_metrics)
    return jsonify(data)


@app.route("/api/session")
def api_session():
    """Return current session ID and basic stats."""
    try:
        tracker = _main._sess  # exposed below
        return jsonify({
            "session_id": tracker._session_id,
            "driver_id":  tracker._driver_id,
            "start_time": tracker._start_time,
        })
    except Exception:
        return jsonify({})



@app.route("/api/alerts")
def api_alerts():
    """Return a clean summary of all active danger/warning trigger conditions."""
    with _main._lock:
        data = dict(_main.latest_metrics)

    ear_danger     = bool(data.get("ear_danger",     False))
    yawn_warning   = bool(data.get("yawn_warning",   False))
    tilt_danger    = bool(data.get("tilt_danger",    False))
    fatigue_danger = bool(data.get("fatigue_danger", False))

    active: list[str] = []
    if ear_danger:
        active.append("ear_sustained")
    if yawn_warning:
        active.append("yawn_rate")
    if tilt_danger:
        active.append("tilt_sustained")
    if fatigue_danger:
        active.append("fatigue_threshold")

    return jsonify({
        "ear_danger":       ear_danger,
        "yawn_warning":     yawn_warning,
        "tilt_danger":      tilt_danger,
        "fatigue_danger":   fatigue_danger,
        "eye_closed_secs":  round(float(data.get("eye_closed_secs",  0.0)), 2),
        "tilt_secs":        round(float(data.get("tilt_secs",        0.0)), 2),
        "yawn_rate_min":    round(float(data.get("yawn_rate_min",    0.0)), 2),
        "fatigue_score":    round(float(data.get("fatigue_score",    0.0)), 2),
        "alert_level":      int(data.get("alert_level", 0)),
        "active_triggers":  active,
    })


@app.route("/api/report/<session_id>")
def api_report(session_id: str):
    """Download PNG report for a given session ID."""
    path = os.path.join("reports", f"report_{session_id}.png")
    if os.path.exists(path):
        return send_file(path, mimetype="image/png")
    return jsonify({"error": "Report not found"}), 404


@app.route("/team")
def team():
    """Render the team portfolio page."""
    return render_template("team.html")


@app.route("/api/project_info")
def project_info():
    """Dynamically return project tech stack info."""
    return jsonify({
        "projectName": "NeuroGuard v2.0",
        "projectDescription": "Real-time AI driver drowsiness monitoring system using MediaPipe face landmarks, EAR/MAR analysis, head pose estimation, and gaze tracking with an ensemble fatigue scoring model.",
        "version": "2.0.0",
        "technologies": ["React", "Python", "Flask", "MediaPipe", "OpenCV", "SocketIO", "Chart.js"],
        "frameworks": ["Flask", "React (CDN)"],
        "backend": ["Python", "Flask", "SocketIO"],
        "database": ["N/A (Stateless)"],
        "apis": ["MediaPipe Vision API"],
        "deployment": "Local / Railway / Render"
    })


@app.route("/video_feed")
def video_feed():
    """MJPEG video stream of the processed camera feed."""
    import time
    def generate():
        while True:
            with _main._lock:
                frame_bytes = _main.latest_frame
            if frame_bytes:
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n\r\n"
                    + frame_bytes +
                    b"\r\n"
                )
            time.sleep(0.03)  # ~30 fps cap, prevents busy-loop
    return Response(generate(), mimetype="multipart/x-mixed-replace; boundary=frame")


# ─── Background SocketIO emitter ──────────────────────────────────────────────

def _emit_loop() -> None:
    """Emit live metrics via SocketIO every 100 ms."""
    import time
    while True:
        with _main._lock:
            data = dict(_main.latest_metrics)
        if data:  # only emit when detection has started
            socketio.emit("metrics", data)
        time.sleep(0.1)


# ─── Entry point ─────────────────────────────────────────────────────────────

def start_dashboard(camera_idx: int = 0, experimental: bool = True) -> None:
    """
    Start the detection loop in a background thread and launch Flask.

    Args:
        camera_idx:   Webcam index.
        experimental: Enable experimental modules.
    """
    t = threading.Thread(
        target=_main.run_detection,
        kwargs={"camera_idx": camera_idx, "experimental": experimental, "dashboard": True, "headless": True},
        daemon=True,
    )
    t.start()

    threading.Thread(target=_emit_loop, daemon=True).start()

    port = int(os.getenv("FLASK_PORT", "5050"))
    print(f"Dashboard running -> http://localhost:{port}")
    socketio.run(app, host="0.0.0.0", port=port, debug=False, allow_unsafe_werkzeug=True)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="NeuroGuard Web Dashboard")
    parser.add_argument("--camera",       type=int,  default=int(os.getenv("CAMERA_INDEX", "0")))
    parser.add_argument("--experimental", type=lambda x: x.lower() != "false", default=True)
    args = parser.parse_args()
    start_dashboard(camera_idx=args.camera, experimental=args.experimental)
