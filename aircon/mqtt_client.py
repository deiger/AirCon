from dataclasses import fields
import enum
import logging
import time
import paho.mqtt.client as mqtt

from .aircon import Device
from .properties import AcWorkMode, FglOperationMode
from .temp_quirk import decode_env_temp, decode_setpoint

_BIRTH_REFRESH_DEBOUNCE = 10.0


class MqttClient(mqtt.Client):

  def __init__(self, client_id: str, mqtt_topics: dict, devices: [Device], on_birth=None):
    super().__init__(client_id=client_id, clean_session=True)
    self._mqtt_topics = mqtt_topics
    self._devices = devices
    self._on_birth = on_birth
    self._last_birth_refresh = None

    self.on_connect = self.mqtt_on_connect
    self.on_message = self.mqtt_on_message
    self.on_disconnect = self.mqtt_on_disconnect

  def mqtt_on_connect(self, client: mqtt.Client, userdata, flags, rc):
    logging.info('MQTT connected to broker rc=%s (flags=%s)', rc, flags)
    if rc != mqtt.CONNACK_ACCEPTED:
      return
    for device in self._devices:
      client.subscribe([(self._mqtt_topics['sub'].format(device.mac_address, data_field.name), 0)
                        for data_field in fields(device.get_all_properties())])
    # Subscribe to subscription updates.
    client.subscribe('$SYS/broker/log/M/subscribe/#')
    if self._mqtt_topics.get('birth'):
      client.subscribe(self._mqtt_topics['birth'])

    # The broker keeps the retained 'offline' will after any disconnect, so announce that we
    # are back on every (re)connect, not only once at start-up.
    if 'lwt' in self._mqtt_topics:
      self.publish(self._mqtt_topics['lwt'], payload='online', retain=True)

    # Do not publish the cached properties here: right after start-up they are still the
    # dataclass defaults (e.g. t_power=ON, t_work_mode=AUTO) and Home Assistant would briefly
    # show a phantom "on / auto". Query the device instead; the fresh values are published by
    # the property change listeners as the replies arrive.
    self._last_birth_refresh = None
    if self._on_birth:
      self._on_birth()
    else:
      for device in self._devices:
        device.queue_status()

  def mqtt_on_disconnect(self, client: mqtt.Client, userdata, rc):
    # Reconnection is driven by mqtt_loop() in __main__; here we only make it visible.
    logging.warning('MQTT disconnected from broker rc=%s', rc)

  def mqtt_on_message(self, client: mqtt.Client, userdata, message: mqtt.MQTTMessage):
    logging.info('MQTT message Topic: {}, Payload {}'.format(message.topic, message.payload))
    if self._mqtt_topics.get('birth') and message.topic == self._mqtt_topics['birth']:
      if message.payload == b'online' and not message.retain:
        now = time.monotonic()
        if self._on_birth and (self._last_birth_refresh is None or
                               now - self._last_birth_refresh >= _BIRTH_REFRESH_DEBOUNCE):
          self._last_birth_refresh = now
          self._on_birth()
      return
    if message.topic.startswith('$SYS/broker/log/M/subscribe'):
      return self.mqtt_on_subscribe(message.payload)
    mac_address = message.topic.rsplit('/', 3)[1]
    prop_name = message.topic.rsplit('/', 3)[2]
    payload = message.payload.decode('utf-8')
    if prop_name == 't_work_mode':
      if payload == 'fan_only':
        payload = 'FAN'

    for device in self._devices:
      if device.mac_address != mac_address:
        continue
      chosen_device = device

    try:
      chosen_device.queue_command(prop_name, payload.upper())
    except Exception:
      logging.exception('Failed to parse value {} for property {}'.format(
          payload.upper(), prop_name))

  def mqtt_on_subscribe(self, payload: bytes):
    # The last segment in the space delimited string is the topic.
    topic = payload.decode('utf-8').rsplit(' ', 1)[-1]
    if topic not in self._mqtt_topics['pub']:
      return
    mac_address = topic.rsplit('/', 3)[1]
    prop_name = topic.rsplit('/', 3)[2]

    for device in self._devices:
      if device.mac_address != mac_address:
        continue
      chosen_device = device

    self.mqtt_publish_update(chosen_device.mac_address,
                             prop_name,
                             chosen_device.get_property(prop_name),
                             retain=False)

  def mqtt_publish_update(self,
                          mac_address: str,
                          property_name: str,
                          value,
                          retain: bool = False) -> None:
    if property_name in ('f_temp_in', 't_temp'):
      device = next((item for item in self._devices if item.mac_address == mac_address), None)
      if device is not None:
        if property_name == 'f_temp_in':
          value = decode_env_temp(device.model, value)
        else:
          value = decode_setpoint(device.model, value)
    if isinstance(value, enum.Enum):
      payload = 'fan_only' if (value is AcWorkMode.FAN or
                               value is FglOperationMode.FAN) else value.name.lower()
    else:
      payload = str(value)
    self.publish(self._mqtt_topics['pub'].format(mac_address, property_name),
                 payload=payload.encode('utf-8'),
                 retain=retain)
