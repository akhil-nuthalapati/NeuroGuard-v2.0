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

# Per-trigger cooldown defaults (seconds)
_DANGER_COOLDOWN:  float = 4.0
_WARNING_COOLDOWN: float = 6.0


def _make_tone(freq: int, duration: float, volume: float) -> np.ndarray:
    t    = np.linspace(0, duration, int(SAMPLE_RATE * duration), endpoint=False)
    wave = (np.sin(2 * np.pi * freq * t) * volume).astype(np.float32)
    return wave


def _make_urgent_tone(freq: int, duration: float, volume: float, pulses: int = 3) -> np.ndarray:
    """Create a pulsed urgent tone (beep-beep-beep pattern) for danger signals."""
    pulse_dur = duration / pulses
    pause_dur = pulse_dur * 0.3
    t_pulse   = np.linspace(0, pulse_dur, int(SAMPLE_RATE * pulse_dur), endpoint=False)
    pulse     = (np.sin(2 * np.pi * freq * t_pulse) * volume).astype(np.float32)
    pause     = np.zeros(int(SAMPLE_RATE * pause_dur), dtype=np.float32)
    full      = np.concatenate([np.concatenate([pulse, pause]) for _ in range(pulses)])
    return full


class AlertManager:
    """
    Manages 3-level drowsiness alerts with visual HUD overlay and audio tones.
    Each named trigger has its own independent cooldown so multiple simultaneous
    danger conditions can each sound without blocking one another.

    Args:
        alarm_volume: Volume 0.0–1.0.
        cooldown: Default minimum seconds between repeated audio alerts (per trigger).
    """

    def __init__(self, alarm_volume: float = 0.8, cooldown: float = 5.0) -> None:
        self.alarm_volume = alarm_volume
        self.cooldown     = cooldown
        self._last_alert_time: float = 0.0   # kept for legacy trigger()
        self._sd_ok: bool = False

        # Per-trigger last-fire times for independent cooldowns
        self._trigger_times: dict[str, float] = {}

        # Pre-generate level tones (standard)
        self._tones: dict[int, np.ndarray] = {
            1: _make_tone(440,  0.3, alarm_volume),
            2: _make_tone(880,  0.5, alarm_volume),
            3: _make_tone(1200, 0.8, alarm_volume),
        }

        # Pre-generate named-trigger tones
        self._trigger_tones: dict[str, np.ndarray] = {
            # EAR sustained — three short sharp beeps at 1000 Hz
            "ear_sustained":       _make_urgent_tone(1000, 0.9, alarm_volume, pulses=3),
            # Head tilt sustained — two long warning beeps at 780 Hz
            "tilt_sustained":      _make_urgent_tone(780,  1.2, alarm_volume, pulses=2),
            # Fatigue threshold — escalating single long beep at 950 Hz
            "fatigue_threshold":   _make_urgent_tone(950,  0.8, alarm_volume, pulses=3),
            # Frequent yawning — two softer warning beeps at 520 Hz
            "yawn_rate":           _make_urgent_tone(520,  0.8, alarm_volume * 0.75, pulses=2),
        }

        self._init_audio()

    def _init_audio(self) -> None:
        try:
            import sounddevice  # noqa: F401
            self._sd_ok = True
        except Exception:
            self._sd_ok = False

    def _play_array(self, wave: np.ndarray) -> None:
        """Play a raw numpy audio array in a daemon thread."""
        if not self._sd_ok:
            return

        def _play() -> None:
            try:
                import sounddevice as sd
                sd.play(wave, samplerate=SAMPLE_RATE, blocking=True)
            except Exception:
                pass

        threading.Thread(target=_play, daemon=True).start()

    def _play_tone(self, level: int) -> None:
        if not self._sd_ok or level not in self._tones:
            return
        self._play_array(self._tones[level])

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

    # ------------------------------------------------------------------
    # Named-trigger alert methods (per-trigger independent cooldowns)
    # ------------------------------------------------------------------

    def _can_fire(self, trigger_key: str, cooldown_secs: float) -> bool:
        """Return True if the trigger's cooldown has elapsed."""
        now  = time.time()
        last = self._trigger_times.get(trigger_key, 0.0)
        if now - last >= cooldown_secs:
            self._trigger_times[trigger_key] = now
            return True
        return False

    def trigger_danger(self, trigger_key: str, cooldown: float = _DANGER_COOLDOWN) -> None:
        """
        Fire a DANGER-level alert for the named trigger with its own cooldown.

        Args:
            trigger_key: Unique identifier for this danger source
                         (e.g. 'ear_sustained', 'tilt_sustained', 'fatigue_threshold').
            cooldown:    Per-trigger cooldown in seconds.
        """
        if not self._can_fire(trigger_key, cooldown):
            return

        tone = self._trigger_tones.get(trigger_key, self._tones[2])
        self._play_array(tone)

    def trigger_warning(self, trigger_key: str, cooldown: float = _WARNING_COOLDOWN) -> None:
        """
        Fire a WARNING-level alert for the named trigger with its own cooldown.

        Args:
            trigger_key: Unique identifier for this warning source
                         (e.g. 'yawn_rate').
            cooldown:    Per-trigger cooldown in seconds.
        """
        if not self._can_fire(trigger_key, cooldown):
            return

        tone = self._trigger_tones.get(trigger_key, self._tones[1])
        self._play_array(tone)

    # ------------------------------------------------------------------
    # Legacy level-based trigger (kept for backward compat)
    # ------------------------------------------------------------------

    def trigger(self, alert_level: int, metrics: dict[str, Any]) -> None:
        """Fire an alert at the specified level (with cooldown). Legacy method."""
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

        # Build active-trigger badges
        active_triggers: list[str] = []
        if metrics.get("ear_danger"):
            active_triggers.append(f"EAR {metrics.get('eye_closed_secs', 0):.1f}s")
        if metrics.get("yawn_warning"):
            active_triggers.append(f"YAWN {metrics.get('yawn_rate_min', 0):.1f}/min")
        if metrics.get("tilt_danger"):
            active_triggers.append(f"TILT {metrics.get('tilt_secs', 0):.1f}s")
        if metrics.get("fatigue_danger"):
            active_triggers.append("FAT≥50%")

        # Metrics lines
        lines = [
            f"EAR  : {metrics.get('ear_avg', 0):.3f}",
            f"MAR  : {metrics.get('mar', 0):.3f}",
            f"Pitch: {metrics.get('pitch', 0):.1f}deg",
            f"Yaw  : {metrics.get('yaw', 0):.1f}deg",
            f"Blink: {metrics.get('blink_rate', 0):.1f}/min",
            f"Yawns: {metrics.get('yawn_count', 0)} ({metrics.get('yawn_rate_min', 0):.1f}/min)",
            f"Fat% : {metrics.get('fatigue_score', 0):.1f}%",
            f"Time : {int(metrics.get('session_time', 0))}s",
            f"FPS  : {metrics.get('fps', 0)}",
        ]
        for i, line in enumerate(lines):
            cv2.putText(out, line, (8, 65 + i * 24),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.50, (0, 255, 120), 1)

        # Active-trigger badges below metrics
        if active_triggers:
            badge_y = 65 + len(lines) * 24 + 8
            for badge in active_triggers:
                cv2.putText(out, f"! {badge}", (8, badge_y),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 60, 255), 1)
                badge_y += 20

        # Alert border flash for level 2+
        if alert_level >= 2:
            cv2.rectangle(out, (0, 0), (w - 1, h - 1), color, 4)

        return out

    def reset_cooldown(self) -> None:
        self._last_alert_time = 0.0
        self._trigger_times.clear()
