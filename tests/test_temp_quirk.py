"""Tests for Smart-1-110 Fahrenheit indoor-temperature and setpoint quirks."""

import unittest

from aircon.temp_quirk import (CURRENT_TEMPERATURE_TEMPLATE, SETPOINT_F,
                               TEMPERATURE_COMMAND_TEMPLATE,
                               TEMPERATURE_STATE_TEMPLATE, decode_env_temp,
                               decode_setpoint, encode_setpoint,
                               model_has_fahrenheit_env_temp_offset)


class TempQuirkTests(unittest.TestCase):

  def test_model_match(self):
    self.assertTrue(model_has_fahrenheit_env_temp_offset('Smart-1-110-fld'))
    self.assertTrue(model_has_fahrenheit_env_temp_offset('Smart-1-110'))
    self.assertFalse(model_has_fahrenheit_env_temp_offset('AP-WA14E'))
    self.assertFalse(model_has_fahrenheit_env_temp_offset(''))

  def test_decode_subtracts_100_for_fld(self):
    self.assertEqual(decode_env_temp('Smart-1-110-fld', 168), 68)
    self.assertEqual(decode_env_temp('Smart-1-110-fld', 168.0), 68.0)
    self.assertEqual(decode_env_temp('Smart-1-110', 178), 78)

  def test_decode_leaves_normal_fahrenheit_alone(self):
    self.assertEqual(decode_env_temp('Smart-1-110-fld', 73), 73)
    self.assertEqual(decode_env_temp('Smart-1-110-fld', 81.0), 81.0)

  def test_decode_ignores_other_models(self):
    self.assertEqual(decode_env_temp('AP-WA14E', 168), 168)

  def test_discovery_template_is_idempotent(self):
    self.assertIn('>= 100', CURRENT_TEMPERATURE_TEMPLATE)
    self.assertIn('>= 61', TEMPERATURE_STATE_TEMPLATE)
    self.assertIn('< 61', TEMPERATURE_COMMAND_TEMPLATE)

  def test_decode_setpoint_table(self):
    self.assertEqual(decode_setpoint('Smart-1-110-fld', 4), 68)
    self.assertEqual(decode_setpoint('Smart-1-110-fld', 6), 72)
    self.assertEqual(decode_setpoint('Smart-1-110-fld', 7), 74)
    self.assertEqual(decode_setpoint('Smart-1-110-fld', 11), 82)
    self.assertEqual(decode_setpoint('Smart-1-110', 0), 61)
    self.assertEqual(decode_setpoint('Smart-1-110-fld', 14), 86)

  def test_even_above_70(self):
    for native in range(5, 13):
      fahr = decode_setpoint('Smart-1-110-fld', native)
      self.assertEqual(fahr % 2, 0, msg=f'native {native} -> {fahr}')

  def test_decode_setpoint_already_fahrenheit(self):
    self.assertEqual(decode_setpoint('Smart-1-110-fld', 68), 68)
    self.assertEqual(decode_setpoint('Smart-1-110-fld', 74), 74)

  def test_decode_setpoint_ignores_other_models(self):
    self.assertEqual(decode_setpoint('AP-WA14E', 4), 4)

  def test_encode_setpoint_fahrenheit_to_native(self):
    self.assertEqual(encode_setpoint('Smart-1-110-fld', 68), 4)
    self.assertEqual(encode_setpoint('Smart-1-110-fld', 72), 6)
    self.assertEqual(encode_setpoint('Smart-1-110-fld', 74), 7)
    self.assertEqual(encode_setpoint('Smart-1-110-fld', 73), 7)
    self.assertEqual(encode_setpoint('Smart-1-110-fld', 61), 0)
    self.assertEqual(encode_setpoint('Smart-1-110-fld', 86), 14)

  def test_encode_setpoint_already_native(self):
    self.assertEqual(encode_setpoint('Smart-1-110-fld', 4), 4)
    self.assertEqual(encode_setpoint('Smart-1-110-fld', 11), 11)

  def test_encode_setpoint_clamps(self):
    self.assertEqual(encode_setpoint('Smart-1-110-fld', -1), 0)
    self.assertEqual(encode_setpoint('Smart-1-110-fld', 50), 14)
    self.assertEqual(encode_setpoint('Smart-1-110-fld', 99), 14)

  def test_native_roundtrip(self):
    for native, fahr in enumerate(SETPOINT_F):
      self.assertEqual(encode_setpoint('Smart-1-110-fld', fahr), native)
      self.assertEqual(decode_setpoint('Smart-1-110-fld', native), fahr)


if __name__ == '__main__':
  unittest.main()
