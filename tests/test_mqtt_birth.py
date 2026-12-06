"""Regression tests for Home Assistant MQTT birth handling."""

from dataclasses import dataclass
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from aircon.mqtt_client import MqttClient, mqtt


@dataclass
class Properties:
  t_power: int = 0


class BirthTests(unittest.TestCase):

  def setUp(self):
    self.devices = [MagicMock(mac_address='a'), MagicMock(mac_address='b')]
    for device in self.devices:
      device.get_all_properties.return_value = Properties()
    self.on_birth = MagicMock()
    self.client = MqttClient('isolated-test', {
        'sub': 'hisense/{}/{}/command',
        'lwt': 'availability',
        'birth': 'custom/status'
    }, self.devices, self.on_birth)
    self.client.publish = MagicMock()
    self.broker = MagicMock()

  def message(self, topic, payload, retain=False):
    self.client.mqtt_on_message(self.broker, None,
                                SimpleNamespace(topic=topic, payload=payload, retain=retain))

  def test_connect_subscribes_and_schedules_refresh(self):
    self.client.mqtt_on_connect(self.broker, None, {}, mqtt.CONNACK_ACCEPTED)
    self.broker.subscribe.assert_any_call('custom/status')
    self.on_birth.assert_called_once_with()
    for device in self.devices:
      device.queue_status.assert_not_called()
      device.queue_command.assert_not_called()

  @patch('aircon.mqtt_client.time.monotonic')
  def test_offline_retained_and_debounce(self, clock):
    clock.return_value = 100
    self.message('custom/status', b'offline')
    self.message('custom/status', b'online', retain=True)
    self.on_birth.assert_not_called()
    self.message('custom/status', b'online')
    self.message('custom/status', b'online')
    self.assertEqual(self.on_birth.call_count, 1)
    clock.return_value = 110
    self.message('custom/status', b'online')
    self.assertEqual(self.on_birth.call_count, 2)

  @patch('aircon.mqtt_client.time.monotonic')
  def test_reconnect_resets_debounce(self, clock):
    clock.return_value = 100
    self.message('custom/status', b'online')
    clock.return_value = 102
    self.client.mqtt_on_connect(self.broker, None, {}, mqtt.CONNACK_ACCEPTED)
    clock.return_value = 103
    self.message('custom/status', b'online')
    self.assertEqual(self.on_birth.call_count, 3)

  def test_no_birth_callback_falls_back_to_device_reads(self):
    self.client._on_birth = None
    self.client.mqtt_on_connect(self.broker, None, {}, mqtt.CONNACK_ACCEPTED)
    for device in self.devices:
      device.queue_status.assert_called_once_with()
    self.message('custom/status', b'online')
    self.on_birth.assert_not_called()

  def test_no_birth_topic_is_not_subscribed(self):
    del self.client._mqtt_topics['birth']
    self.client.mqtt_on_connect(self.broker, None, {}, mqtt.CONNACK_ACCEPTED)
    self.assertFalse(
        any(call.args == ('custom/status',) for call in self.broker.subscribe.call_args_list))

  def test_existing_command_routing(self):
    self.message('hisense/a/t_power/command', b'off')
    self.devices[0].queue_command.assert_called_once_with('t_power', 'OFF')
    self.devices[1].queue_command.assert_not_called()


if __name__ == '__main__':
  unittest.main()
