"""MODULE 4 — AlertManager: multi-level alert system with HUD overlay and audio."""

from __future__ import annotations

import threading
import time
from typing import Any

import cv2
import numpy as np


# Alert level color scheme: BGR
LEVEL_COLORS = {
    0: (0,   200,  0  ),   # Green  — normal
    1: (0,   200, 255),   # Yellow — warning
    2: (0,   140, 255),   # Orange — danger
    3: (0,    0,  220),   # Red    — critical
}

LEVEL_LABELS = {0: "NORMAL", 1: "WARNING", 2: "DANGER", 3: "CRITICAL"}

SAMPLE_RATE = 44100


def _make_tone(freq: int, duration: float, volume: float) -> np.ndarray:
    t    = np.linspace(0, duration, int(SAMPLE_RATE * duration), endpoint=False)
    wave = (np.sin(2 * np.pi * freq * t) * volume).astype(np.float32)
    return wave


class AlertManager:
    """
    Manages 3-level drowsiness alerts with visual HUD overlay and audio tones.

    Args:
        alarm_volume: Volume 0.0–1.0.
        cooldown: Minimum seconds between repeated audio alerts.
    """

    def __init__(self, alarm_volume: float = 0.8, cooldown: float = 5.0) -> None:
        self.alarm_volume = alarm_volume
        self.cooldown     = cooldown
        self._last_alert_time: float = 0.0
        self._sd_ok: bool = False

        # Pre-generate tones
        self._tones: dict[int, np.ndarray] = {
            1: _make_tone(440,  0.3, alarm_volume),
            2: _make_tone(880,  0.5, alarm_volume),
            3: _make_tone(1200, 0.8, alarm_volume),
        }

        self._init_audio()

    def _init_audio(self) -> None:
        try:
            import sounddevice  # noqa: F401
            self._sd_ok = True
        except Exception:
            self._sd_ok = False

    def _play_tone(self, level: int) -> None:
        if not self._sd_ok or level not in self._tones:
            return

        def _play() -> None:
            try:
                import sounddevice as sd
                sd.play(self._tones[level], samplerate=SAMPLE_RATE, blocking=True)
            except Exception:
                pass

        threading.Thread(target=_play, daemon=True).start()

    def _tts_warn(self) -> None:
        def _speak() -> None:
            try:
                import pyttsx3
                engine = pyttsx3.init()
                engine.setProperty("rate", 180)
                engine.say("Wake up! Danger!")
                engine.runAndWait()
            except Exception:
                pass

        threading.Thread(target=_speak, daemon=True).start()

    def trigger(self, alert_level: int, metrics: dict[str, Any]) -> None:
        """Fire an alert at the specified level (with cooldown)."""
        now = time.time()
        if alert_level == 0 or (now - self._last_alert_time) < self.cooldown:
            return

        self._last_alert_time = now
        self._play_tone(alert_level)

        if alert_level == 3:
            self._tts_warn()

    def draw_overlay(
        self,
        frame: np.ndarray,
        alert_level: int,
        metrics: dict[str, Any],
    ) -> np.ndarray:
        """Draw the HUD overlay on the frame."""
        out   = frame.copy()
        h, w  = out.shape[:2]
        color = LEVEL_COLORS.get(alert_level, LEVEL_COLORS[0])
        label = LEVEL_LABELS.get(alert_level, "NORMAL")

        # Semi-transparent side panel
        overlay = out.copy()
        cv2.rectangle(overlay, (0, 0), (270, h), (15, 15, 15), -1)
        cv2.addWeighted(overlay, 0.6, out, 0.4, 0, out)

        # Alert banner
        cv2.rectangle(out, (0, 0), (270, 40), color, -1)
        cv2.putText(out, f"[{label}]", (8, 28),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.75, (255, 255, 255), 2)

        # Metrics
        lines = [
            f"EAR  : {metrics.get('ear_avg', 0):.3f}",
            f"MAR  : {metrics.get('mar', 0):.3f}",
            f"Pitch: {metrics.get('pitch', 0):.1f}deg",
            f"Yaw  : {metrics.get('yaw', 0):.1f}deg",
            f"Blink: {metrics.get('blink_rate', 0):.1f}/min",
            f"Yawns: {metrics.get('yawn_count', 0)}",
            f"Fat% : {metrics.get('fatigue_score', 0):.1f}%",
            f"Time : {int(metrics.get('session_time', 0))}s",
            f"FPS  : {metrics.get('fps', 0)}",
        ]
        for i, line in enumerate(lines):
            cv2.putText(out, line, (8, 65 + i * 24),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.50, (0, 255, 120), 1)

        # Alert border flash for level 2+
        if alert_level >= 2:
            cv2.rectangle(out, (0, 0), (w - 1, h - 1), color, 4)

        return out

    def reset_cooldown(self) -> None:
        self._last_alert_time = 0.0
