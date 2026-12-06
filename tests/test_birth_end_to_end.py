"""Exercise the local MQTT-to-read path with an offline test device."""

import asyncio
from dataclasses import fields
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock

from aircon.__main__ import query_status_device
from aircon.aircon import AcDevice
from aircon.mqtt_client import MqttClient
from aircon.properties import Power


class BirthEndToEndTests(unittest.IsolatedAsyncioTestCase):

  async def test_birth_enqueues_reads_then_fresh_response_is_published(self):
    config = {
        'name': 'test',
        'app': 'test',
        'model': 'test',
        'sw_version': 'test',
        'mac_address': 'test',
        'ip_address': '127.0.0.1',
        'temp_type': 'C',
        'lanip_key': 'test-only-fake-key',
        'lanip_key_id': 0
    }
    device = AcDevice(config, MagicMock())
    refresh = asyncio.Event()
    loop = asyncio.get_running_loop()
    client = MqttClient(
        'isolated-test', {
            'sub': 'hisense/{}/{}/command',
            'pub': 'hisense/{}/{}/status',
            'lwt': 'availability',
            'birth': 'homeassistant/status'
        }, [device], lambda: loop.call_soon_threadsafe(refresh.set))
    client.publish = MagicMock()
    device.add_property_change_listener(client.mqtt_publish_update)
    worker = asyncio.create_task(query_status_device(device, refresh))
    try:
      await asyncio.sleep(0.01)
      while not device.commands_queue.empty():
        device.commands_queue.get_nowait()
      client.mqtt_on_message(
          None, None, SimpleNamespace(topic='homeassistant/status', payload=b'online',
                                      retain=False))
      await asyncio.sleep(0.05)
      requests = []
      while not device.commands_queue.empty():
        requests.append(device.commands_queue.get_nowait())
      self.assertEqual(len(requests), len(fields(device.get_all_properties())))
      self.assertTrue(
          all(item.command['cmds'][0]['cmd']['method'] == 'GET' and item.updater is None
              for item in requests))
      client.publish.assert_not_called()
      device.update_property('t_power', Power.OFF)
      self.assertTrue(
          any(call.args[0] == 'hisense/test/t_work_mode/status' and
              call.kwargs.get('payload') == b'off' for call in client.publish.call_args_list))
    finally:
      worker.cancel()
      with self.assertRaises(asyncio.CancelledError):
        await worker
