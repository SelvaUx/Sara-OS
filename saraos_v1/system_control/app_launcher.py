"""system_control/app_launcher.py — Launch/close Linux applications."""
import subprocess
import logging

log = logging.getLogger("sara_os.app_launcher")

APP_ALIASES = {
    "browser":       "firefox",
    "files":         "nautilus",
    "terminal":      "gnome-terminal",
    "editor":        "gedit",
    "vscode":        "code",
    "vs code":       "code",
    "code":          "code",
    "music":         "rhythmbox",
    "video":         "vlc",
    "calculator":    "gnome-calculator",
    "settings":      "gnome-control-center",
}


def launch(app_name: str) -> bool:
    cmd = APP_ALIASES.get(app_name.lower(), app_name)
    try:
        subprocess.Popen([cmd], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        log.info(f"Launched: {cmd}")
        return True
    except FileNotFoundError:
        log.warning(f"App not found: {cmd}")
        return False


def close(app_name: str) -> bool:
    try:
        subprocess.run(["pkill", "-f", app_name], check=False)
        return True
    except Exception as e:
        log.error(f"Close error: {e}")
        return False
