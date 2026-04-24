"""system_control/network_control.py — Network & connectivity helpers."""
import subprocess
import logging

log = logging.getLogger("sara_os.network")


def get_ip() -> str:
    result = subprocess.run(["hostname", "-I"], capture_output=True, text=True)
    return result.stdout.strip().split()[0] if result.stdout.strip() else "Unknown"


def wifi_status() -> dict:
    result = subprocess.run(["nmcli", "-t", "-f", "NAME,STATE", "c", "show", "--active"],
                            capture_output=True, text=True)
    lines = [l.split(":") for l in result.stdout.strip().split("\n") if l]
    return {"connections": [{l[0]: l[1]} for l in lines if len(l) == 2]}


def toggle_wifi(enable: bool):
    state = "on" if enable else "off"
    subprocess.run(["nmcli", "radio", "wifi", state])
    log.info(f"📶 WiFi → {state}")


def check_internet() -> bool:
    try:
        subprocess.run(["ping", "-c", "1", "-W", "2", "8.8.8.8"],
                       capture_output=True, check=True)
        return True
    except subprocess.CalledProcessError:
        return False
