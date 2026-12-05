"""Tests for bounded, coalesced status refreshes."""

import asyncio
import unittest
from unittest.mock import patch

from aircon.__main__ import query_status_device


class FakeDevice:

  def __init__(self):
    self.commands_queue = self
    self.pending = 11
    self.refreshes = 0

  def qsize(self):
    return self.pending

  def queue_status(self):
    self.refreshes += 1
    self.pending += 45


class WorkerTests(unittest.IsolatedAsyncioTestCase):

  async def test_births_coalesce_while_backlog_is_blocked(self):
    device = FakeDevice()
    refresh = asyncio.Event()
    real_sleep = asyncio.sleep

    async def short_sleep(_delay):
      await real_sleep(0.001)

    with patch('aircon.__main__.asyncio.sleep', side_effect=short_sleep):
      worker = asyncio.create_task(query_status_device(device, refresh))
      try:
        refresh.set()
        refresh.set()
        await real_sleep(0.02)
        self.assertEqual(device.refreshes, 0)
        device.pending = 0
        await real_sleep(0.02)
        self.assertEqual(device.refreshes, 1)
        await real_sleep(0.02)
        self.assertEqual(device.refreshes, 1)
        device.pending = 0
        await real_sleep(0.02)
        self.assertEqual(device.refreshes, 1)
        refresh.set()
        await real_sleep(0.02)
        self.assertEqual(device.refreshes, 2)
      finally:
        worker.cancel()
        with self.assertRaises(asyncio.CancelledError):
          await worker
