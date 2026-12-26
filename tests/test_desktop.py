"""Restart tests use temporary data and real Windows named events; no paid calls."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import httpx
import desktop
import server
from test_talk import fixture


class RestartEvent(unittest.TestCase):
    def test_no_running_instance_is_not_an_error(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertFalse(desktop.request_restart(folder))

    def test_signal_is_scoped_to_profile_and_cleared_on_close(self):
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as other:
            event = desktop.Restart(folder)
            try:
                self.assertFalse(desktop.request_restart(other))
                self.assertEqual(desktop.win.WaitForSingleObject(event.handle, 0), desktop.win.WAIT_TIMEOUT)
                self.assertTrue(desktop.request_restart(folder))
                self.assertEqual(desktop.win.WaitForSingleObject(event.handle, 0), desktop.win.WAIT_OBJECT_0)
            finally:
                event.close()
            self.assertFalse(desktop.request_restart(folder))

    def test_console_and_windowed_source_launchers_share_identity(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(sys, "executable", str(Path(sys.executable).with_name("python.exe"))):
                console = desktop.event_name(folder)
            with patch.object(sys, "executable", str(Path(sys.executable).with_name("pythonw.exe"))):
                self.assertEqual(console, desktop.event_name(folder))


class RestartBoundary(unittest.IsolatedAsyncioTestCase):
    async def test_host_only_restart_capability_and_persistence(self):
        with tempfile.TemporaryDirectory() as folder:
            event = desktop.Restart(folder)
            talk = server.Talk(folder, restart=event.signal)
            try:
                rid = (await talk.command("host", {"action":"create", "setup":fixture()}))["id"]
                talk.share = {"room":rid}
                talk.codes = {"visitor":"watch", "participant":"player"}
                self.assertTrue(talk.snapshot("host", rid, "self")["can_restart"])
                self.assertNotIn("can_restart", talk.snapshot("watch", rid, "self"))
                lan = server.make_app(talk, True, "https://lan.test")
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=lan),base_url="https://lan.test") as client:
                    for token in ("visitor","participant",talk.owner):
                        res = await client.post("/api/do",json={"action":"restart","id":rid},headers={"Authorization":"Bearer "+token})
                        self.assertIn(res.status_code,(400,401))
                self.assertEqual(desktop.win.WaitForSingleObject(event.handle,0),desktop.win.WAIT_TIMEOUT)
                local = server.make_app(talk, False, "http://127.0.0.1:8400")
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=local),base_url="http://127.0.0.1:8400") as client:
                    res = await client.post("/api/do",json={"action":"restart"},headers={"Authorization":"Bearer "+talk.owner})
                    self.assertEqual(res.status_code,200)
                    self.assertEqual(desktop.win.WaitForSingleObject(event.handle,0),desktop.win.WAIT_OBJECT_0)
                    self.assertFalse(talk.snapshot("host",rid,"self")["can_restart"])
                    res = await client.post("/api/do",json={"action":"restart"},headers={"Authorization":"Bearer "+talk.owner})
                    self.assertEqual(res.status_code,400)
            finally:
                await talk.shutdown()
                event.close()
            reopened = server.Talk(folder)
            try:
                self.assertIn(rid,reopened.rooms)
                self.assertFalse(reopened.snapshot("host",rid,"self")["can_restart"])
                self.assertEqual(reopened.share,{})
                self.assertIsNone(reopened.active)
            finally:
                await reopened.shutdown()
