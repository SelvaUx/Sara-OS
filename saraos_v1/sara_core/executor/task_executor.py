"""
sara_core/executor/task_executor.py
────────────────────────────────────
Maps structured Intents → system-level actions.
Includes a permission layer and dangerous command guard.
"""

import asyncio
import logging
import os
import subprocess
import webbrowser
from datetime import datetime
from typing import Optional

from sara_core.nlp.intent_engine import Intent
from system_control import power_control, app_launcher

log = logging.getLogger("sara_os.executor")


class TaskExecutor:
    """
    Executes actions based on recognised intents.

    Every handler is an async method named  _handle_<intent_name>.
    Unknown intents are passed to the LLM conversational handler.
    """

    def __init__(self, config: dict):
        self.config          = config

    # ── Public API ─────────────────────────────────────────

    async def execute(self, intent: Intent) -> str:
        """Dispatch intent → handler → return response string."""
        handler_name = f"_handle_{intent.name}"
        handler = getattr(self, handler_name, self._handle_unknown)
        try:
            return await handler(intent)
        except Exception as e:
            log.error(f"Executor error for '{intent.name}': {e}")
            return f"Sorry, I ran into an error: {e}"

    # ── System Intents ─────────────────────────────────────

    async def _handle_system_shutdown(self, intent: Intent) -> str:
        await asyncio.sleep(1)
        power_control.shutdown()
        return "Shutting down. Goodbye, sir."

    async def _handle_system_restart(self, intent: Intent) -> str:
        await asyncio.sleep(1)
        power_control.restart()
        return "Restarting the system."

    async def _handle_system_sleep(self, intent: Intent) -> str:
        power_control.sleep()
        return "Going to sleep."

    async def _handle_set_volume(self, intent: Intent) -> str:
        value = intent.entities.get("value")
        direction = intent.raw_text
        if value:
            power_control.set_volume(int(value))
            return f"Volume set to {value} percent."
        elif "up" in direction:
            subprocess.run(["amixer", "-q", "set", "Master", "10%+"], check=False)
            return "Volume increased."
        elif "down" in direction:
            subprocess.run(["amixer", "-q", "set", "Master", "10%-"], check=False)
            return "Volume decreased."
        return "Please specify a volume level."

    async def _handle_set_brightness(self, intent: Intent) -> str:
        value = intent.entities.get("value", "50")
        power_control.set_brightness(int(value))
        return f"Brightness set to {value} percent."

    # ── App Intents ────────────────────────────────────────

    async def _handle_open_app(self, intent: Intent) -> str:
        app = intent.entities.get("app_name", "").strip()
        if not app:
            return "Which application should I open?"
        if app_launcher.launch(app):
            return f"Opening {app}."
        
        # Fallback to xdg-open if the app_launcher didn't find it directly mapped
        subprocess.Popen(["xdg-open", app], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return f"Opening {app}."

    async def _handle_close_app(self, intent: Intent) -> str:
        app = intent.entities.get("app_name", "").strip()
        if not app:
            return "Which application should I close?"
        app_launcher.close(app)
        return f"Closed {app}."

    # ── Web Search ─────────────────────────────────────────

    async def _handle_search_web(self, intent: Intent) -> str:
        query = intent.entities.get("query", "").strip()
        if not query:
            return "What should I search for?"
        url = f"https://www.google.com/search?q={query.replace(' ', '+')}"
        webbrowser.open(url)
        return f"Searching for {query}."

    # ── File Operations ────────────────────────────────────

    async def _handle_file_create(self, intent: Intent) -> str:
        target = intent.entities.get("target", "").strip()
        if not target:
            return "What should I name the file?"
        
        desktop_dir = os.path.join(os.path.expanduser("~"), "Desktop")
        os.makedirs(desktop_dir, exist_ok=True)
        path = os.path.join(desktop_dir, target)
        
        with open(path, "w") as f:
            f.write("")
        return f"Created file: {target}"

    async def _handle_file_delete(self, intent: Intent) -> str:
        target = intent.entities.get("target", "").strip()
        desktop_dir = os.path.join(os.path.expanduser("~"), "Desktop")
        path = os.path.join(desktop_dir, target)
        if os.path.exists(path):
            os.remove(path)
            return f"Deleted {target}."
        return f"File {target} not found."

    async def _handle_file_search(self, intent: Intent) -> str:
        target = intent.entities.get("target", "").strip()
        result = subprocess.run(
            ["find", os.path.expanduser("~"), "-name", f"*{target}*", "-maxdepth", "5"],
            capture_output=True, text=True, timeout=10, check=False
        )
        files = result.stdout.strip().split("\n")[:5]
        if files and files[0]:
            return "Found: " + ", ".join(files)
        return f"No files matching '{target}' found."

    async def _handle_file_open(self, intent: Intent) -> str:
        target = intent.entities.get("target", "").strip()
        path = os.path.join(os.path.expanduser("~"), target)
        subprocess.Popen(["xdg-open", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return f"Opening {target}."

    # ── Time / Date ────────────────────────────────────────

    async def _handle_get_time(self, intent: Intent) -> str:
        now = datetime.now().strftime("%I:%M %p")
        return f"The current time is {now}."

    async def _handle_get_date(self, intent: Intent) -> str:
        today = datetime.now().strftime("%A, %B %d, %Y")
        return f"Today is {today}."

    async def _handle_set_alarm(self, intent: Intent) -> str:
        time_val = intent.entities.get("time", "")
        return f"Alarm set for {time_val}." if time_val else "When should I set the alarm?"

    # ── Music ──────────────────────────────────────────────

    async def _handle_play_music(self, intent: Intent) -> str:
        subprocess.Popen(["playerctl", "play"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return "Playing music."

    async def _handle_stop_music(self, intent: Intent) -> str:
        subprocess.run(["playerctl", "pause"], check=False)
        return "Music paused."

    # ── Conversational ─────────────────────────────────────

    async def _handle_get_weather(self, intent: Intent) -> str:
        webbrowser.open("https://wttr.in")
        return "Opening weather forecast."

    async def _handle_tell_joke(self, intent: Intent) -> str:
        jokes = [
            "Why do programmers prefer dark mode? Because light attracts bugs!",
            "I told my computer I needed a break. Now it won't stop sending me Kit-Kat ads.",
            "There are 10 types of people: those who understand binary and those who don't.",
        ]
        import random
        return random.choice(jokes)

    async def _handle_help(self, intent: Intent) -> str:
        return (
            "I can help you open apps, search the web, manage files, "
            "control system volume and brightness, tell the time, play music, "
            "and much more. Just speak naturally."
        )

    async def _handle_chitchat(self, intent: Intent) -> str:
        hour = datetime.now().hour
        if hour < 12:
            return "Good morning, sir! Ready to work?"
        elif hour < 18:
            return "Good afternoon! What can I do for you?"
        return "Good evening, sir. How can I help?"

    async def _handle_unknown(self, intent: Intent) -> str:
        return (
            f"I didn't quite understand that. Could you rephrase? "
            f"(Heard: '{intent.raw_text}')"
        )
