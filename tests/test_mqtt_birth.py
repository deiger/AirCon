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
        'sub': 'hisense/{}/{}/command', 'lwt': 'availability'
    }, self.devices, self.on_birth)
    self.client.publish = MagicMock()
    self.broker = MagicMock()

  def message(self, topic, payload):
    self.client.mqtt_on_message(self.broker, None, SimpleNamespace(topic=topic, payload=payload))

  @patch('aircon.mqtt_client.time.monotonic', return_value=100)
  def test_connect_requests_reads_and_subscribes_to_birth(self, clock):
    self.client.mqtt_on_connect(self.broker, None, {}, mqtt.CONNACK_ACCEPTED)
    self.assertTrue(any(c.args == ('homeassistant/status',) for c in self.broker.subscribe.call_args_list))
    for device in self.devices:
      device.queue_status.assert_called_once_with()
      device.queue_command.assert_not_called()
    self.message('homeassistant/status', b'online')
    for device in self.devices:
      device.queue_status.assert_called_once_with()
    self.on_birth.assert_called_once_with()
    self.message('homeassistant/status', b'online')
    self.on_birth.assert_called_once_with()

  @patch('aircon.mqtt_client.time.monotonic')
  def test_online_refreshes_after_debounce_offline_does_not(self, clock):
    clock.return_value = 100
    self.client.mqtt_on_connect(self.broker, None, {}, mqtt.CONNACK_ACCEPTED)
    clock.return_value = 111
    self.message('homeassistant/status', b'offline')
    self.message('homeassistant/status', b'online')
    self.message('homeassistant/status', b'online')
    for device in self.devices:
      device.queue_status.assert_called_once_with()
      device.queue_command.assert_not_called()
    self.on_birth.assert_called_once_with()

  def test_existing_command_routing(self):
    self.message('hisense/a/t_power/command', b'off')
    self.devices[0].queue_command.assert_called_once_with('t_power', 'OFF')
    self.devices[1].queue_command.assert_not_called()


if __name__ == '__main__':
  unittest.main()
