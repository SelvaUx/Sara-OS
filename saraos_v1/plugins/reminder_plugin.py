"""
plugins_sample/reminder_plugin.py
───────────────────────────────────
Reminder & Alarm Plugin for Sara OS.
Stores reminders in memory and triggers TTS at the set time.
"""

import asyncio
import logging
from datetime import datetime, timedelta

from sara_core.plugins.plugin_manager import SaraPlugin
from sara_core.nlp.intent_engine import Intent

log = logging.getLogger("sara_plugin.reminder")


class ReminderPlugin(SaraPlugin):
    name = "reminder_plugin"
    description = "Sets timed reminders and alarms"
    supported_intents = ["set_alarm", "set_reminder"]
    version = "1.0.0"

    def __init__(self, config: dict):
        super().__init__(config)
        self._reminders: list[dict] = []

    async def execute(self, intent: Intent, memory) -> str:
        time_str  = intent.entities.get("time", "").strip()
        query     = intent.entities.get("query", "time's up").strip() or "Your reminder is up!"

        if not time_str:
            return "Please specify a time for the reminder."

        trigger_time = self._parse_time(time_str)
        if trigger_time is None:
            return f"I couldn't understand the time '{time_str}'. Try '5 minutes' or '3:30 PM'."

        delay_sec = (trigger_time - datetime.now()).total_seconds()
        if delay_sec <= 0:
            return "That time has already passed."

        asyncio.create_task(self._fire_reminder(delay_sec, query))
        formatted = trigger_time.strftime("%I:%M %p")
        log.info(f"⏰ Reminder set: '{query}' at {formatted}")
        return f"Reminder set for {formatted}: {query}"

    async def _fire_reminder(self, delay_sec: float, message: str):
        await asyncio.sleep(delay_sec)
        log.info(f"🔔 Reminder firing: {message}")
        # Import TTS here to avoid circular dependency
        import subprocess
        subprocess.run(["notify-send", "Sara OS Reminder", message])

    def _parse_time(self, time_str: str):
        import re
        now = datetime.now()

        # "in X minutes / hours"
        m = re.search(r"in\s+(\d+)\s+(minute|hour|second)", time_str)
        if m:
            val, unit = int(m.group(1)), m.group(2)
            delta = {
                "second": timedelta(seconds=val),
                "minute": timedelta(minutes=val),
                "hour":   timedelta(hours=val),
            }.get(unit, timedelta(minutes=val))
            return now + delta

        # "3:30 PM" or "15:30"
        for fmt in ("%I:%M %p", "%I:%M%p", "%H:%M"):
            try:
                t = datetime.strptime(time_str.upper().strip(), fmt)
                result = now.replace(hour=t.hour, minute=t.minute, second=0, microsecond=0)
                if result <= now:
                    result += timedelta(days=1)
                return result
            except ValueError:
                continue
        return None
