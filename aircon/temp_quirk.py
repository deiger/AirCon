"""Model-specific temperature reporting quirks.

Smart-1-110 (AEH-W4E1 / hismart-us) units in Fahrenheit display mode:

* Indoor temperature (`f_temp_in`) is actual Fahrenheit + 100
  (168 means 68°F). See https://github.com/deiger/AirCon/issues/119
* Setpoint (`t_temp`) is Celsius minus 16, the native 6-bit control field
  (4 means 20°C = 68°F). Sending 61–86 into that field is what makes the
  unit jump to 99 (#241).
* Rounded C→F turns odd above 70°F (23°C → 73). Use an even-F table so
  plus/minus stays on 72, 74, 76...

"""

FAHRENHEIT_PLUS_100_MODELS = {
    'Smart-1-110',
    'Smart-1-110-fld',
}

ENV_TEMP_OFFSET = 100
ENV_TEMP_QUIRK_MIN = 100

CELSIUS_SETPOINT_OFFSET = 16
FAHRENHEIT_SETPOINT_MIN = 61
NATIVE_SETPOINT_MIN = 0
NATIVE_SETPOINT_MAX = 14

# native 0..14 (16–30°C). Even Fahrenheit from 70 up, unique except 85 for 29°C.
SETPOINT_F = [61, 63, 64, 66, 68, 70, 72, 74, 76, 78, 80, 82, 84, 85, 86]

CURRENT_TEMPERATURE_TEMPLATE = (
    '{{ value | float(0) - 100 if value | float(0) >= 100 else value }}')

TEMPERATURE_STATE_TEMPLATE = (
    '{% set v = value | float(0) %}'
    '{% set t = [61, 63, 64, 66, 68, 70, 72, 74, 76, 78, 80, 82, 84, 85, 86] %}'
    '{% if v >= 61 %}{{ v }}'
    '{% elif v | int >= 0 and v | int < 15 %}{{ t[v | int] }}'
    '{% else %}{{ v }}{% endif %}')

TEMPERATURE_COMMAND_TEMPLATE = (
    '{% set v = value | float(0) %}'
    '{% set t = [61, 63, 64, 66, 68, 70, 72, 74, 76, 78, 80, 82, 84, 85, 86] %}'
    '{% if v < 61 %}{{ [[v | int, 0] | max, 14] | min }}'
    '{% else %}'
    '{% set ns = namespace(i=0, d=999) %}'
    '{% for f in t %}'
    '{% set d = (f - v) | abs %}'
    '{% if d <= ns.d %}{% set ns.d = d %}{% set ns.i = loop.index0 %}{% endif %}'
    '{% endfor %}{{ ns.i }}{% endif %}')


def model_has_fahrenheit_env_temp_offset(model: str) -> bool:
  return (model or '') in FAHRENHEIT_PLUS_100_MODELS


def decode_env_temp(model: str, value):
  """Return the indoor temperature that should be shown to Home Assistant."""
  if value is None:
    return value
  try:
    numeric = float(value)
  except (TypeError, ValueError):
    return value
  if model_has_fahrenheit_env_temp_offset(model) and numeric >= ENV_TEMP_QUIRK_MIN:
    return numeric - ENV_TEMP_OFFSET
  return numeric


def decode_setpoint(model: str, value):
  """Return the setpoint in Fahrenheit for Home Assistant."""
  if value is None:
    return value
  try:
    numeric = float(value)
  except (TypeError, ValueError):
    return value
  if not model_has_fahrenheit_env_temp_offset(model):
    return numeric
  if numeric >= FAHRENHEIT_SETPOINT_MIN:
    return numeric
  native = int(round(numeric))
  native = max(NATIVE_SETPOINT_MIN, min(NATIVE_SETPOINT_MAX, native))
  return SETPOINT_F[native]


def encode_setpoint(model: str, value):
  """Return the native C-16 setpoint to send to the device."""
  if value is None:
    return value
  try:
    numeric = float(value)
  except (TypeError, ValueError):
    return value
  if not model_has_fahrenheit_env_temp_offset(model):
    return int(round(numeric))
  if numeric < FAHRENHEIT_SETPOINT_MIN:
    native = int(round(numeric))
    return max(NATIVE_SETPOINT_MIN, min(NATIVE_SETPOINT_MAX, native))
  best_i = 0
  best_d = 999
  for i, fahr in enumerate(SETPOINT_F):
    dist = abs(fahr - numeric)
    if dist <= best_d:
      best_d = dist
      best_i = i
  return best_i
