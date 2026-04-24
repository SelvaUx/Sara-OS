import asyncio
import logging
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any

from core import SaraConfig, event_bus, security, metrics

logger = logging.getLogger("sara.system")

class SystemController:
    """Controls system-level operations."""
    
    def __init__(self, config: SaraConfig):
        self.config = config
    
    async def execute(self, intent: str, params: Dict[str, Any]) -> Tuple[bool, str]:
        """Execute system command based on intent."""
        await metrics.record("system_command", 1)
        
        handlers = {
            "system_shutdown": self._handle_shutdown,
            "system_reboot": self._handle_reboot,
            "system_sleep": self._handle_sleep,
            "volume_control": self._handle_volume,
            "brightness_control": self._handle_brightness,
            "app_control": self._handle_app,
            "file_operation": self._handle_file,
            "network_control": self._handle_network,
            "time_query": self._handle_time,
            "system_status": self._handle_status,
        }
        
        handler = handlers.get(intent)
        if handler:
            try:
                result = await handler(params)
                await security.log_command(f"{intent}:{params}", result[1])
                return result
            except Exception as e:
                logger.error(f"System command failed: {e}")
                await event_bus.emit("system_error", str(e))
                return False, f"Error: {str(e)}"
        
        return False, f"Unknown intent: {intent}"
    
    async def _handle_shutdown(self, params: Dict) -> Tuple[bool, str]:
        """Handle shutdown command."""
        delay = params.get("delay", 0)
        msg = f"Shutting down in {delay} seconds" if delay > 0 else "Shutting down now"
        
        if delay > 0:
            await asyncio.sleep(delay)
        
        await event_bus.emit("system_shutdown", None)
        
        # Use DBus for clean shutdown
        proc = await asyncio.create_subprocess_exec(
            "dbus-send", "--system", "--print-reply",
            "--dest=org.freedesktop.login1", "/org/freedesktop/login1",
            "org.freedesktop.login1.Manager.PowerOff", "boolean:true",
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL
        )
        await proc.wait()
        return True, "System shutting down"
    
    async def _handle_reboot(self, params: Dict) -> Tuple[bool, str]:
        """Handle reboot command."""
        delay = params.get("delay", 0)
        
        if delay > 0:
            await asyncio.sleep(delay)
        
        await event_bus.emit("system_reboot", None)
        
        proc = await asyncio.create_subprocess_exec(
            "dbus-send", "--system", "--print-reply",
            "--dest=org.freedesktop.login1", "/org/freedesktop/login1",
            "org.freedesktop.login1.Manager.Reboot", "boolean:true",
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL
        )
        await proc.wait()
        return True, "System rebooting"
    
    async def _handle_sleep(self, params: Dict) -> Tuple[bool, str]:
        """Handle sleep/suspend."""
        proc = await asyncio.create_subprocess_exec(
            "systemctl", "suspend",
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL
        )
        await proc.wait()
        return True, "System suspending"
    
    async def _handle_volume(self, params: Dict) -> Tuple[bool, str]:
        """Handle volume control."""
        action = params.get("action", "set")
        
        if action == "mute":
            proc = await asyncio.create_subprocess_exec(
                "amixer", "set", "Master", "mute",
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.PIPE
            )
            await proc.wait()
            return True, "Volume muted"
        
        elif action == "unmute":
            proc = await asyncio.create_subprocess_exec(
                "amixer", "set", "Master", "unmute",
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.PIPE
            )
            await proc.wait()
            return True, "Volume unmuted"
        
        elif action == "increase":
            amount = params.get("amount", 10)
            proc = await asyncio.create_subprocess_exec(
                "amixer", "set", "Master", f"{amount}%+",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            stdout, _ = await proc.communicate()
            return True, f"Volume increased by {amount}%"
        
        elif action == "decrease":
            amount = params.get("amount", 10)
            proc = await asyncio.create_subprocess_exec(
                "amixer", "set", "Master", f"{amount}%-",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            stdout, _ = await proc.communicate()
            return True, f"Volume decreased by {amount}%"
        
        else:
            level = params.get("level", 50)
            proc = await asyncio.create_subprocess_exec(
                "amixer", "set", "Master", f"{level}%",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            stdout, _ = await proc.communicate()
            return True, f"Volume set to {level}%"
    
    async def _handle_brightness(self, params: Dict) -> Tuple[bool, str]:
        """Handle brightness control."""
        action = params.get("action", "set")
        
        # Find brightness device
        brightness_path = None
        for path in Path("/sys/class/backlight").glob("*"):
            brightness_path = path / "brightness"
            max_brightness_path = path / "max_brightness"
            if brightness_path.exists():
                break
        
        if not brightness_path:
            return False, "No brightness control found"
        
        max_brightness = 100
        if max_brightness_path.exists():
            max_brightness = int(open(max_brightness_path).read().strip())
        
        current = int(open(brightness_path).read().strip())
        current_pct = int((current / max_brightness) * 100)
        
        if action == "increase":
            amount = params.get("amount", 10)
            new_pct = min(100, current_pct + amount)
        elif action == "decrease":
            amount = params.get("amount", 10)
            new_pct = max(5, current_pct - amount)
        else:
            new_pct = params.get("level", 50)
        
        new_value = int((new_pct / 100) * max_brightness)
        
        proc = await asyncio.create_subprocess_exec(
            "pkexec", "tee", str(brightness_path),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL
        )
        await proc.communicate(str(new_value).encode())
        
        return True, f"Brightness set to {new_pct}%"
    
    async def _handle_app(self, params: Dict) -> Tuple[bool, str]:
        """Handle application control."""
        action = params.get("action", "open")
        app = params.get("app", "").lower()
        
        # Common app mappings
        app_map = {
            "browser": "firefox",
            "chrome": "google-chrome",
            "editor": "gedit",
            "terminal": "gnome-terminal",
            "files": "nautilus",
            "music": "rhythmbox",
            "video": "totem",
            "calculator": "gnome-calculator",
            "settings": "gnome-control-center",
        }
        
        actual_app = app_map.get(app, app)
        
        if action in ["open", "launch", "start", "run"]:
            proc = await asyncio.create_subprocess_exec(
                actual_app,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
                start_new_session=True
            )
            return True, f"Opened {app}"
        
        elif action in ["close", "quit", "kill"]:
            proc = await asyncio.create_subprocess_exec(
                "pkill", "-f", actual_app,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.PIPE
            )
            await proc.wait()
            return True, f"Closed {app}"
        
        return False, f"Unknown app action: {action}"
    
    async def _handle_file(self, params: Dict) -> Tuple[bool, str]:
        """Handle file operations."""
        action = params.get("action", "list")
        path = params.get("path", os.path.expanduser("~"))
        
        if action == "list":
            try:
                entries = os.listdir(path)
                return True, f"Contents of {path}: {', '.join(entries[:20])}"
            except Exception as e:
                return False, str(e)
        
        elif action == "create":
            filepath = Path(path) / params.get("filename", "newfile.txt")
            filepath.write_text(params.get("content", ""))
            return True, f"Created {filepath}"
        
        elif action == "delete":
            filepath = Path(path)
            if filepath.is_dir():
                shutil.rmtree(filepath)
            else:
                filepath.unlink()
            return True, f"Deleted {path}"
        
        elif action == "search":
            pattern = params.get("pattern", "*")
            matches = list(Path(path).rglob(pattern))
            return True, f"Found {len(matches)} matches"
        
        return False, f"Unknown file action: {action}"
    
    async def _handle_network(self, params: Dict) -> Tuple[bool, str]:
        """Handle network control."""
        action = params.get("action", "status")
        interface = params.get("interface", "wifi")
        
        if interface == "wifi":
            if action in ["on", "enable", "connect"]:
                proc = await asyncio.create_subprocess_exec(
                    "nmcli", "radio", "wifi", "on",
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE
                )
                await proc.wait()
                return True, "WiFi enabled"
            
            elif action in ["off", "disable", "disconnect"]:
                proc = await asyncio.create_subprocess_exec(
                    "nmcli", "radio", "wifi", "off",
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE
                )
                await proc.wait()
                return True, "WiFi disabled"
            
            elif action == "status":
                proc = await asyncio.create_subprocess_exec(
                    "nmcli", "connection", "show", "--active",
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE
                )
                stdout, _ = await proc.communicate()
                return True, stdout.decode().strip()
        
        elif interface == "bluetooth":
            if action in ["on", "enable"]:
                proc = await asyncio.create_subprocess_exec(
                    "bluetoothctl", "power", "on",
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL
                )
                await proc.wait()
                return True, "Bluetooth enabled"
            
            elif action in ["off", "disable"]:
                proc = await asyncio.create_subprocess_exec(
                    "bluetoothctl", "power", "off",
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL
                )
                await proc.wait()
                return True, "Bluetooth disabled"
        
        return False, f"Unknown network action: {action} on {interface}"
    
    async def _handle_time(self, params: Dict) -> Tuple[bool, str]:
        """Handle time queries."""
        from datetime import datetime
        now = datetime.now()
        return True, f"It is {now.strftime('%I:%M %p on %A, %B %d, %Y')}"
    
    async def _handle_status(self, params: Dict) -> Tuple[bool, str]:
        """Handle system status queries."""
        # CPU usage
        cpu_proc = await asyncio.create_subprocess_exec(
            "cat", "/proc/loadavg",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        cpu_stdout, _ = await cpu_proc.communicate()
        load = cpu_stdout.decode().split()[:3]
        
        # Memory
        mem_proc = await asyncio.create_subprocess_exec(
            "free", "-h",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        mem_stdout, _ = await mem_proc.communicate()
        mem_lines = mem_stdout.decode().split('\n')
        mem_info = mem_lines[1].split() if len(mem_lines) > 1 else []
        
        # Disk
        disk_proc = await asyncio.create_subprocess_exec(
            "df", "-h", "/",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        disk_stdout, _ = await disk_proc.communicate()
        disk_lines = disk_stdout.decode().split('\n')
        disk_info = disk_lines[1].split() if len(disk_lines) > 1 else []
        
        status = (
            f"CPU Load: {', '.join(load)}. "
            f"Memory: {' '.join(mem_info[2:4]) if len(mem_info) > 3 else 'N/A'}. "
            f"Disk: {' '.join(disk_info[3:5]) if len(disk_info) > 4 else 'N/A'}"
        )
        
        await event_bus.emit("system_status", status)
        return True, status
    
    async def get_running_apps(self) -> List[str]:
        """Get list of running applications."""
        proc = await asyncio.create_subprocess_exec(
            "ps", "-e", "-o", "comm=",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        stdout, _ = await proc.communicate()
        apps = set(stdout.decode().strip().split('\n'))
        return sorted(apps)
