"""system_control/power_control.py — System power management."""
import subprocess
import logging

log = logging.getLogger("sara_os.power_control")


def shutdown():
    log.info("⚡ System shutdown initiated.")
    subprocess.run(["systemctl", "poweroff"])


def restart():
    log.info("🔄 System restart initiated.")
    subprocess.run(["systemctl", "reboot"])


def sleep():
    log.info("💤 System suspend initiated.")
    subprocess.run(["systemctl", "suspend"])


def set_volume(level: int):
    """Set master volume 0–100."""
    level = max(0, min(100, level))
    subprocess.run(["amixer", "-q", "set", "Master", f"{level}%"])
    log.info(f"🔊 Volume → {level}%")


def set_brightness(level: int):
    """Set display brightness 0–100."""
    level = max(0, min(100, level))
    subprocess.run(["brightnessctl", "set", f"{level}%"])
    log.info(f"💡 Brightness → {level}%")
