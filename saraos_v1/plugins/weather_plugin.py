"""
plugins_sample/weather_plugin.py
──────────────────────────────────
Weather Plugin for Sara OS.
Uses wttr.in API (no key needed) for weather data.
"""

import asyncio
import logging

from sara_core.plugins.plugin_manager import SaraPlugin
from sara_core.nlp.intent_engine import Intent

log = logging.getLogger("sara_plugin.weather")


class WeatherPlugin(SaraPlugin):
    name = "weather_plugin"
    description = "Fetches current weather using wttr.in"
    supported_intents = ["get_weather"]
    version = "1.0.0"

    async def execute(self, intent: Intent, memory) -> str:
        city = intent.entities.get("query", "").strip()
        if not city:
            # Try to recall last known city from memory
            city = memory.recall("home_city") or "your city"

        try:
            import aiohttp
            url = f"https://wttr.in/{city.replace(' ', '+')}?format=3"
            async with aiohttp.ClientSession() as session:
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=5)) as resp:
                    if resp.status == 200:
                        data = await resp.text()
                        return f"Weather update: {data.strip()}"
                    return "Sorry, I couldn't fetch the weather right now."
        except Exception as e:
            log.error(f"Weather fetch error: {e}")
            return "Weather service is unavailable. Please check your internet connection."
