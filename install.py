#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""NeuroGuard v2.0 — Auto Installer & Setup Script"""

import subprocess
import sys
import os
import shutil
import argparse

# Force UTF-8 output on Windows
if sys.platform == "win32":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")


def colored(text: str, code: int) -> str:
    return f"\033[{code}m{text}\033[0m"


def green(t: str) -> str: return colored(t, 32)
def red(t: str) -> str:   return colored(t, 31)
def yellow(t: str) -> str: return colored(t, 33)
def cyan(t: str) -> str:   return colored(t, 36)


DIRECTORIES = ["data", "logs", "models", "alerts", "reports", "static/sounds"]

ENV_DEFAULTS = """EAR_THRESHOLD=0.25
MAR_THRESHOLD=0.7
CONSECUTIVE_FRAMES=20
YAWN_FRAMES=15
HEAD_TILT_THRESHOLD=20
ALERT_COOLDOWN=5
ALARM_VOLUME=0.8
CAMERA_INDEX=0
FLASK_PORT=5050
ENABLE_LOGGING=true
ENABLE_EXPERIMENTAL=true
SESSION_DURATION_WARNING=120
BLINK_RATE_WINDOW=60
"""


def check_python() -> bool:
    if sys.version_info < (3, 10):
        print(red(f"[FAIL] Python 3.10+ required. Got {sys.version}"))
        return False
    print(green(f"[OK]   Python {sys.version.split()[0]} detected"))
    return True


def load_packages() -> list[str]:
    req_path = os.path.join(os.path.dirname(__file__), "requirements.txt")
    if not os.path.exists(req_path):
        print(red("✗ requirements.txt not found"))
        sys.exit(1)
    with open(req_path) as f:
        return [ln.strip() for ln in f if ln.strip() and not ln.startswith("#")]


def install_packages(packages: list[str], repair: bool = False) -> list[str]:
    failed: list[str] = []
    for pkg in packages:
        flag = "--force-reinstall" if repair else ""
        cmd = [sys.executable, "-m", "pip", "install", pkg, "-q"]
        if flag:
            cmd.append(flag)
        print(yellow(f"  Installing {pkg}..."), end=" ", flush=True)
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode == 0:
            print(green("[OK]"))
        else:
            print(red("[FAIL]"))
            failed.append(pkg)
    return failed


def create_directories() -> None:
    for d in DIRECTORIES:
        os.makedirs(d, exist_ok=True)
        print(green(f"[OK]   Created /{d}"))


def create_env() -> None:
    if not os.path.exists(".env"):
        if os.path.exists(".env.example"):
            shutil.copy(".env.example", ".env")
        else:
            with open(".env", "w") as f:
                f.write(ENV_DEFAULTS)
        print(green("[OK]   Created .env"))
    else:
        print(yellow("  .env already exists -- skipping"))


def verify_imports(packages: list[str]) -> list[str]:
    import importlib
    name_map = {
        "opencv-python": "cv2", "flask-socketio": "flask_socketio",
        "scikit-learn": "sklearn", "python-dotenv": "dotenv",
        "Pillow": "PIL", "reportlab": "reportlab",
    }
    failed: list[str] = []
    for pkg in packages:
        base = pkg.split("==")[0]
        mod = name_map.get(base, base.replace("-", "_").lower())
        try:
            importlib.import_module(mod)
            print(green(f"  [OK]   {base} importable"))
        except ImportError:
            print(red(f"  [FAIL] {base} import failed"))
            failed.append(base)
    return failed


def main() -> None:
    parser = argparse.ArgumentParser(description="NeuroGuard v2.0 Installer")
    parser.add_argument("--repair", action="store_true", help="Force reinstall all packages")
    args = parser.parse_args()

    print(cyan("=" * 55))
    print(cyan("  NeuroGuard v2.0 — Auto Installer"))
    print(cyan("=" * 55))

    if not check_python():
        sys.exit(1)

    packages = load_packages()
    failed = install_packages(packages, repair=args.repair)
    create_directories()
    create_env()

    print(cyan("\n--- Import Verification ---"))
    bad_imports = verify_imports(packages)

    print(cyan("=" * 55))
    if failed or bad_imports:
        print(red(f"[WARN] Failed installs : {failed}"))
        print(red(f"[WARN] Bad imports     : {bad_imports}"))
        print(yellow("       Run: python install.py --repair"))
    else:
        print(green("[DONE] All dependencies installed successfully!"))
        print(green("       Run: python main.py --camera 0"))
    print(cyan("=" * 55))


if __name__ == "__main__":
    main()
