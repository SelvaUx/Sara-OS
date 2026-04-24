"""
SaraOS Weather Plugin
Provides weather information and forecasts.
Supports offline cached data and online API fallback.
"""

import asyncio
import json
import logging
import time
from datetime import datetime, timedelta
from pathlib import Path

from core.plugin_system import SaraPlugin, PluginInfo

logger = logging.getLogger("sara.plugins.weather")

class WeatherPlugin(SaraPlugin):
    info = PluginInfo(
        name="Weather",
        version="1.0.0",
        description="Weather information and forecasts",
        author="SaraOS",
        intents=["weather_query", "weather_forecast"],
        priority=4
    )
    
    def __init__(self):
        super().__init__()
        self.cache = {}
        self.cache_time = None
        self.cache_duration = 1800  # 30 minutes
        self.config_path = Path("/opt/sara/config/weather.json")
        self.api_key = None
        self.location = "auto"
        self.units = "metric"  # metric or imperial
    
    async def initialize(self):
        """Load weather configuration."""
        try:
            if self.config_path.exists():
                with open(self.config_path, 'r') as f:
                    config = json.load(f)
                    self.api_key = config.get("api_key")
                    self.location = config.get("location", "auto")
                    self.units = config.get("units", "metric")
        except Exception as e:
            logger.warning(f"Could not load weather config: {e}")
        
        # Try to auto-detect location
        if self.location == "auto":
            await self._detect_location()
    
    async def _detect_location(self):
        """Auto-detect location using IP geolocation."""
        try:
            import aiohttp
            async with aiohttp.ClientSession() as session:
                async with session.get("http://ip-api.com/json/", timeout=5) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        self.location = f"{data['lat']},{data['lon']}"
                        logger.info(f"Auto-detected location: {data['city']}, {data['country']}")
        except Exception as e:
            logger.warning(f"Could not auto-detect location: {e}")
            self.location = "40.7128,-74.0060"  # Default: New York
    
    async def execute(self, intent: str, params: dict) -> tuple[bool, str]:
        if intent == "weather_query":
            return await self._get_current_weather(params)
        elif intent == "weather_forecast":
            return await self._get_forecast(params)
        return False, "Unknown intent"
    
    async def _get_current_weather(self, params: dict) -> tuple[bool, str]:
        location = params.get("location", self.location)
        
        # Try online API
        weather_data = await self._fetch_weather(location)
        
        if weather_data:
            return self._format_current_weather(weather_data)
        
        # Fallback to cached or simulated
        return await self._get_cached_weather(location)
    
    async def _get_forecast(self, params: dict) -> tuple[bool, str]:
        location = params.get("location", self.location)
        days = params.get("days", 3)
        
        forecast_data = await self._fetch_forecast(location, days)
        
        if forecast_data:
            return self._format_forecast(forecast_data, days)
        
        return False, "Forecast data not available"
    
    async def _fetch_weather(self, location: str) -> dict:
        """Fetch weather from Open-Meteo (free, no API key)."""
        try:
            import aiohttp
            
            # Parse location
            if "," in location:
                lat, lon = location.split(",")
            else:
                # Geocode location name
                lat, lon = await self._geocode(location)
            
            url = (
                f"https://api.open-meteo.com/v1/forecast?"
                f"latitude={lat}&longitude={lon}&"
                f"current=temperature_2m,relative_humidity_2m,apparent_temperature,"
                f"weather_code,wind_speed_10m,wind_direction_10m&"
                f"temperature_unit={'fahrenheit' if self.units == 'imperial' else 'celsius'}&"
                f"wind_speed_unit={'mph' if self.units == 'imperial' else 'kmh'}"
            )
            
            async with aiohttp.ClientSession() as session:
                async with session.get(url, timeout=10) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        self.cache = data
                        self.cache_time = time.time()
                        return data
        except Exception as e:
            logger.warning(f"Weather fetch failed: {e}")
        
        return None
    
    async def _fetch_forecast(self, location: str, days: int) -> dict:
        """Fetch weather forecast."""
        try:
            import aiohttp
            
            if "," in location:
                lat, lon = location.split(",")
            else:
                lat, lon = await self._geocode(location)
            
            url = (
                f"https://api.open-meteo.com/v1/forecast?"
                f"latitude={lat}&longitude={lon}&"
                f"daily=temperature_2m_max,temperature_2m_min,weather_code,"
                f"precipitation_probability_max&"
                f"temperature_unit={'fahrenheit' if self.units == 'imperial' else 'celsius'}&"
                f"forecast_days={days}"
            )
            
            async with aiohttp.ClientSession() as session:
                async with session.get(url, timeout=10) as resp:
                    if resp.status == 200:
                        return await resp.json()
        except Exception as e:
            logger.warning(f"Forecast fetch failed: {e}")
        
        return None
    
    async def _geocode(self, location_name: str) -> tuple[str, str]:
        """Geocode location name to coordinates."""
        try:
            import aiohttp
            url = f"https://geocoding-api.open-meteo.com/v1/search?name={location_name}&count=1"
            
            async with aiohttp.ClientSession() as session:
                async with session.get(url, timeout=10) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        results = data.get("results", [])
                        if results:
                            return str(results[0]["latitude"]), str(results[0]["longitude"])
        except Exception as e:
            logger.warning(f"Geocoding failed: {e}")
        
        return "40.7128", "-74.0060"  # Default
    
    def _format_current_weather(self, data: dict) -> tuple[bool, str]:
        """Format current weather data."""
        current = data.get("current", {})
        temp = current.get("temperature_2m", "N/A")
        unit = data.get("current_units", {}).get("temperature_2m", "°C")
        humidity = current.get("relative_humidity_2m", "N/A")
        feels_like = current.get("apparent_temperature", "N/A")
        wind = current.get("wind_speed_10m", "N/A")
        wind_unit = data.get("current_units", {}).get("wind_speed_10m", "km/h")
        code = current.get("weather_code", 0)
        
        condition = self._weather_code_to_string(code)
        
        response = (
            f"Currently {temp}{unit} with {condition}. "
            f"Feels like {feels_like}{unit}. "
            f"Humidity is {humidity}% and wind speed is {wind} {wind_unit}."
        )
        
        return True, response
    
    def _format_forecast(self, data: dict, days: int) -> tuple[bool, str]:
        """Format forecast data."""
        daily = data.get("daily", {})
        dates = daily.get("time", [])
        max_temps = daily.get("temperature_2m_max", [])
        min_temps = daily.get("temperature_2m_min", [])
        codes = daily.get("weather_code", [])
        
        unit = data.get("daily_units", {}).get("temperature_2m_max", "°C")
        
        response_parts = [f"Here's the {days}-day forecast:"]
        
        for i in range(min(days, len(dates))):
            date = datetime.strptime(dates[i], "%Y-%m-%d").strftime("%A")
            condition = self._weather_code_to_string(codes[i] if i < len(codes) else 0)
            response_parts.append(
                f"{date}: High {max_temps[i]}{unit}, Low {min_temps[i]}{unit}, {condition}"
            )
        
        return True, " ".join(response_parts)
    
    async def _get_cached_weather(self, location: str) -> tuple[bool, str]:
        """Return cached weather or offline message."""
        if self.cache and self.cache_time:
            age = time.time() - self.cache_time
            if age < self.cache_duration:
                success, msg = self._format_current_weather(self.cache)
                return success, f"[Cached data] {msg}"
        
        # Simulated fallback
        return True, (
            "I'm offline right now, but typically this time of day is pleasant. "
            "Connect to the internet for live weather updates."
        )
    
    def _weather_code_to_string(self, code: int) -> str:
        """Convert WMO weather code to string."""
        codes = {
            0: "clear sky",
            1: "mainly clear", 2: "partly cloudy", 3: "overcast",
            45: "foggy", 48: "depositing rime fog",
            51: "light drizzle", 53: "moderate drizzle", 55: "dense drizzle",
            56: "light freezing drizzle", 57: "dense freezing drizzle",
            61: "slight rain", 63: "moderate rain", 65: "heavy rain",
            66: "light freezing rain", 67: "heavy freezing rain",
            71: "slight snow fall", 73: "moderate snow fall", 75: "heavy snow fall",
            77: "snow grains",
            80: "slight rain showers", 81: "moderate rain showers", 82: "violent rain showers",
            85: "slight snow showers", 86: "heavy snow showers",
            95: "thunderstorm", 96: "thunderstorm with hail", 99: "thunderstorm with heavy hail",
        }
        return codes.get(code, "unknown conditions")
