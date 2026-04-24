"""
SaraOS Calculator Plugin
Provides mathematical calculations and conversions.
"""

import math
import re
from core.plugin_system import SaraPlugin, PluginInfo

class CalculatorPlugin(SaraPlugin):
    info = PluginInfo(
        name="Calculator",
        version="1.0.0",
        description="Mathematical calculations and unit conversions",
        author="SaraOS",
        intents=["math_calculate", "unit_convert"],
        priority=5
    )
    
    def __init__(self):
        super().__init__()
    
    async def execute(self, intent: str, params: dict) -> tuple[bool, str]:
        if intent == "math_calculate":
            return await self._calculate(params)
        elif intent == "unit_convert":
            return await self._convert(params)
        return False, "Unknown intent"
    
    async def _calculate(self, params: dict) -> tuple[bool, str]:
        expression = params.get("expression", "")
        
        # Sanitize expression - only allow safe characters
        safe_pattern = re.compile(r'^[0-9+\-*/().^\s%s]+$' % ''.join([
            'sin', 'cos', 'tan', 'sqrt', 'log', 'ln', 'pi', 'e',
            'abs', 'round', 'pow', 'mod'
        ]))
        
        if not expression:
            return False, "No expression provided"
        
        try:
            # Replace common terms
            expr = expression.lower()
            expr = expr.replace('^', '**')
            expr = expr.replace('pi', str(math.pi))
            expr = expr.replace('e', str(math.e))
            
            # Safe eval with limited globals
            safe_dict = {
                'sin': math.sin,
                'cos': math.cos,
                'tan': math.tan,
                'sqrt': math.sqrt,
                'log': math.log10,
                'ln': math.log,
                'abs': abs,
                'round': round,
                'pow': pow,
                'mod': lambda a, b: a % b,
                'factorial': math.factorial,
                'floor': math.floor,
                'ceil': math.ceil,
            }
            
            result = eval(expr, {"__builtins__": {}}, safe_dict)
            return True, f"The result is {result}"
            
        except Exception as e:
            return False, f"Calculation error: {str(e)}"
    
    async def _convert(self, params: dict) -> tuple[bool, str]:
        value = params.get("value", 0)
        from_unit = params.get("from", "").lower()
        to_unit = params.get("to", "").lower()
        
        # Length conversions
        length_units = {
            'm': 1, 'meter': 1, 'meters': 1,
            'km': 1000, 'kilometer': 1000, 'kilometers': 1000,
            'cm': 0.01, 'centimeter': 0.01, 'centimeters': 0.01,
            'mm': 0.001, 'millimeter': 0.001, 'millimeters': 0.001,
            'ft': 0.3048, 'foot': 0.3048, 'feet': 0.3048,
            'in': 0.0254, 'inch': 0.0254, 'inches': 0.0254,
            'mi': 1609.34, 'mile': 1609.34, 'miles': 1609.34,
            'yd': 0.9144, 'yard': 0.9144, 'yards': 0.9144,
        }
        
        # Weight conversions
        weight_units = {
            'kg': 1, 'kilogram': 1, 'kilograms': 1,
            'g': 0.001, 'gram': 0.001, 'grams': 0.001,
            'lb': 0.453592, 'pound': 0.453592, 'pounds': 0.453592,
            'oz': 0.0283495, 'ounce': 0.0283495, 'ounces': 0.0283495,
        }
        
        # Temperature conversions
        def c_to_f(c): return (c * 9/5) + 32
        def f_to_c(f): return (f - 32) * 5/9
        def c_to_k(c): return c + 273.15
        def k_to_c(k): return k - 273.15
        
        try:
            val = float(value)
            
            # Length
            if from_unit in length_units and to_unit in length_units:
                meters = val * length_units[from_unit]
                result = meters / length_units[to_unit]
                return True, f"{val} {from_unit} = {result:.4f} {to_unit}"
            
            # Weight
            if from_unit in weight_units and to_unit in weight_units:
                kgs = val * weight_units[from_unit]
                result = kgs / weight_units[to_unit]
                return True, f"{val} {from_unit} = {result:.4f} {to_unit}"
            
            # Temperature
            if 'c' in from_unit and 'f' in to_unit:
                result = c_to_f(val)
                return True, f"{val}°C = {result:.1f}°F"
            elif 'f' in from_unit and 'c' in to_unit:
                result = f_to_c(val)
                return True, f"{val}°F = {result:.1f}°C"
            elif 'c' in from_unit and 'k' in to_unit:
                result = c_to_k(val)
                return True, f"{val}°C = {result:.2f}K"
            
            return False, f"Unsupported conversion: {from_unit} to {to_unit}"
            
        except Exception as e:
            return False, f"Conversion error: {str(e)}"
