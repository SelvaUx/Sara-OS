"""
SaraOS Smart Home Plugin
Provides IoT and smart home device control.
Supports MQTT-based devices and common smart home protocols.
"""

import asyncio
import json
import logging
from core.plugin_system import SaraPlugin, PluginInfo

logger = logging.getLogger("sara.plugins.smart_home")

class SmartHomePlugin(SaraPlugin):
    info = PluginInfo(
        name="Smart Home",
        version="1.0.0",
        description="Control smart home devices via MQTT",
        author="SaraOS",
        intents=[
            "light_control", "thermostat_control",
            "lock_control", "scene_control"
        ],
        priority=3
    )
    
    def __init__(self):
        super().__init__()
        self.mqtt_client = None
        self.devices = {}
        self.mqtt_broker = "localhost"
        self.mqtt_port = 1883
    
    async def initialize(self):
        """Initialize MQTT connection."""
        try:
            import paho.mqtt.client as mqtt
            
            self.mqtt_client = mqtt.Client()
            self.mqtt_client.on_connect = self._on_mqtt_connect
            self.mqtt_client.on_message = self._on_mqtt_message
            
            # Try to connect
            try:
                self.mqtt_client.connect(self.mqtt_broker, self.mqtt_port, 60)
                self.mqtt_client.loop_start()
                logger.info("MQTT connected")
            except Exception as e:
                logger.warning(f"MQTT not available: {e}")
                self.mqtt_client = None
                
        except ImportError:
            logger.warning("paho-mqtt not installed")
            self.mqtt_client = None
        
        # Load device config
        config_path = "/opt/sara/config/smart_home.json"
        try:
            with open(config_path, 'r') as f:
                self.devices = json.load(f)
        except FileNotFoundError:
            # Create default config
            self.devices = {
                "living_room_light": {
                    "type": "light",
                    "mqtt_topic": "home/living_room/light",
                    "location": "living room"
                },
                "bedroom_light": {
                    "type": "light",
                    "mqtt_topic": "home/bedroom/light",
                    "location": "bedroom"
                },
                "thermostat": {
                    "type": "thermostat",
                    "mqtt_topic": "home/thermostat",
                    "location": "main"
                },
                "front_door": {
                    "type": "lock",
                    "mqtt_topic": "home/front_door",
                    "location": "entrance"
                }
            }
            with open(config_path, 'w') as f:
                json.dump(self.devices, f, indent=2)
    
    def _on_mqtt_connect(self, client, userdata, flags, rc):
        logger.info(f"MQTT connected with code {rc}")
        # Subscribe to device topics
        for device_id, device in self.devices.items():
            topic = device.get("mqtt_topic", "")
            if topic:
                client.subscribe(f"{topic}/status")
    
    def _on_mqtt_message(self, client, userdata, msg):
        logger.debug(f"MQTT message: {msg.topic} = {msg.payload}")
    
    async def execute(self, intent: str, params: dict) -> tuple[bool, str]:
        if intent == "light_control":
            return await self._control_light(params)
        elif intent == "thermostat_control":
            return await self._control_thermostat(params)
        elif intent == "lock_control":
            return await self._control_lock(params)
        elif intent == "scene_control":
            return await self._control_scene(params)
        return False, "Unknown intent"
    
    async def _control_light(self, params: dict) -> tuple[bool, str]:
        action = params.get("action", "toggle")
        location = params.get("location", "living room")
        brightness = params.get("brightness", None)
        
        # Find device by location
        device_id = None
        for did, device in self.devices.items():
            if device.get("location") == location and device.get("type") == "light":
                device_id = did
                break
        
        if not device_id:
            return False, f"No light found in {location}"
        
        device = self.devices[device_id]
        topic = device.get("mqtt_topic", "")
        
        # Build command
        if action in ["on", "turn on", "enable"]:
            payload = {"state": "ON"}
            if brightness:
                payload["brightness"] = brightness
        elif action in ["off", "turn off", "disable"]:
            payload = {"state": "OFF"}
        elif action in ["toggle"]:
            payload = {"state": "TOGGLE"}
        elif action in ["dim", "dimmer"]:
            payload = {"state": "ON", "brightness": brightness or 50}
        elif action in ["brighten", "brighter"]:
            payload = {"state": "ON", "brightness": brightness or 100}
        else:
            payload = {"state": action.upper()}
        
        # Send MQTT command
        if self.mqtt_client:
            self.mqtt_client.publish(f"{topic}/set", json.dumps(payload))
        
        return True, f"Light in {location} turned {payload['state'].lower()}"
    
    async def _control_thermostat(self, params: dict) -> tuple[bool, str]:
        action = params.get("action", "set")
        temperature = params.get("temperature", None)
        mode = params.get("mode", None)
        
        device_id = None
        for did, device in self.devices.items():
            if device.get("type") == "thermostat":
                device_id = did
                break
        
        if not device_id:
            return False, "No thermostat found"
        
        device = self.devices[device_id]
        topic = device.get("mqtt_topic", "")
        
        payload = {}
        
        if temperature:
            payload["temperature"] = float(temperature)
        
        if mode:
            payload["mode"] = mode.upper()
        
        if action in ["increase", "up", "warmer"]:
            payload["temperature_change"] = 1
        elif action in ["decrease", "down", "cooler"]:
            payload["temperature_change"] = -1
        
        if self.mqtt_client:
            self.mqtt_client.publish(f"{topic}/set", json.dumps(payload))
        
        temp_str = f" to {temperature}°" if temperature else ""
        return True, f"Thermostat adjusted{temp_str}"
    
    async def _control_lock(self, params: dict) -> tuple[bool, str]:
        action = params.get("action", "toggle")
        location = params.get("location", "front door")
        
        device_id = None
        for did, device in self.devices.items():
            if device.get("type") == "lock" and location in device.get("location", ""):
                device_id = did
                break
        
        if not device_id:
            return False, f"No lock found at {location}"
        
        device = self.devices[device_id]
        topic = device.get("mqtt_topic", "")
        
        if action in ["lock", "secure"]:
            payload = {"state": "LOCK"}
            status = "locked"
        elif action in ["unlock", "open"]:
            payload = {"state": "UNLOCK"}
            status = "unlocked"
        else:
            payload = {"state": "TOGGLE"}
            status = "toggled"
        
        if self.mqtt_client:
            self.mqtt_client.publish(f"{topic}/set", json.dumps(payload))
        
        return True, f"{location} {status}"
    
    async def _control_scene(self, params: dict) -> tuple[bool, str]:
        scene = params.get("scene", "")
        
        scenes = {
            "movie": {"living_room_light": {"state": "OFF"}, "bedroom_light": {"state": "OFF"}},
            "sleep": {"living_room_light": {"state": "OFF"}, "bedroom_light": {"state": "OFF"}},
            "morning": {"living_room_light": {"state": "ON", "brightness": 80}, 
                       "bedroom_light": {"state": "ON", "brightness": 100}},
            "away": {"living_room_light": {"state": "OFF"}, "bedroom_light": {"state": "OFF"}},
            "home": {"living_room_light": {"state": "ON", "brightness": 100}},
        }
        
        if scene not in scenes:
            return False, f"Unknown scene: {scene}. Available: {', '.join(scenes.keys())}"
        
        scene_config = scenes[scene]
        
        if self.mqtt_client:
            for device_name, settings in scene_config.items():
                for did, device in self.devices.items():
                    if device.get("location") in device_name or device_name in did:
                        topic = device.get("mqtt_topic", "")
                        self.mqtt_client.publish(f"{topic}/set", json.dumps(settings))
        
        return True, f"Scene '{scene}' activated"
    
    async def shutdown(self):
        if self.mqtt_client:
            self.mqtt_client.loop_stop()
            self.mqtt_client.disconnect()
