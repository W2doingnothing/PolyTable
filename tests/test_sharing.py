"""Revocation, cross-seat projection and stale LAN submissions."""
import tempfile
import unittest
from unittest.mock import patch

import engine
import server
import sharing
import ports
from test_polytable import setup


class Invites(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.app=server.Talk(self.tmp.name)
        self.club=self.app.directory.select("")

    async def asyncTearDown(self):
        await self.app.shutdown()
        self.tmp.cleanup()

    async def match(self,remote=True):
        cfg=setup()
        cfg.update(remote_only=remote)
        for s in cfg["seats"]:
            s["model"]="human"
        with patch("engine.secrets.SystemRandom.shuffle"):
            result=await self.app.command("host",dict(action="create",club=self.club["id"],
                revision=self.club["revision"],setup=cfg))
        self.app.share={"room":result["id"]}
        self.r=self.app.rooms[result["id"]]

    def view(self,role):
        return self.app.snapshot(role,"","all")

    async def test_claim_once(self):
        await self.match()
        inv=self.app.invites
        inv.issue(self.r,"seat.1")
        invite=inv.display(self.r)[1]["invite"]
        self.assertIsNone(self.app.access(invite,True))
        token=inv.claim(invite)
        self.assertEqual(self.app.access(token,True),"seat.1")
        with self.assertRaises(ValueError):
            inv.claim(invite)
        with patch("sharing.time.monotonic",return_value=inv.sessions["seat.1"][1]):
            self.assertIsNone(inv.access(token))
        inv.issue(self.r,"seat.1")
        self.assertIsNone(inv.access(token))
        invite=inv.display(self.r)[1]["invite"]
        inv.revoke("seat.1")
        with self.assertRaises(ValueError):
            inv.claim(invite)

    async def test_turn_and_secrets(self):
        await self.match()
        r=self.r
        watch=self.view("watch")
        self.assertNotIn("task",self.view("seat.1")["room"])
        view=self.view("seat.0")
        self.assertNotIn("share",view)
        self.assertNotIn("setup",view["room"])
        task=view["room"]["task"]
        self.assertFalse(view["room"]["god"])
        action=dict(id=r["id"],action="act",step=task["step"],value=dict(target=7,text="仅狼队可见"))
        for role in ("seat.1","watch","director","god","host"):
            with self.assertRaises(ValueError):
                await self.app.command(role,action)
        await self.app.command("seat.0",action)
        self.assertEqual(self.view("watch"),watch)
        self.assertIn("仅狼队可见",str(self.view("seat.1")))
        self.assertNotIn("仅狼队可见",str(self.view("seat.3")))
        self.assertIn("仅狼队可见",str(self.view("god")))
        self.assertNotIn("仅狼队可见",str(list(ports.captions(r,"watch","all"))))
        self.assertIn("仅狼队可见",str(list(ports.captions(r,"seat.0"))))
        for role in ("seat.0","seat.1"):
            with self.assertRaises(ValueError):
                await self.app.command(role,action)
        self.assertEqual(r["step"],1)
        for role in ("seat.0","director","god"):
            for name in ("model","share","expenses","restart","previewDelete","bind","limits","newClub"):
                with self.assertRaises(ValueError):
                    await self.app.command(role,dict(id=r["id"],action=name))

    async def test_host_and_director(self):
        await self.match(False)
        r=self.r
        self.assertEqual(self.view("host")["room"]["my_seat"],0)
        self.assertFalse(self.view("host")["room"]["god"])
        for role in ("director","god","seat.0"):
            with self.assertRaises(ValueError):
                self.app.invites.issue(r,role)
        self.assertFalse(engine.public_room(r,"seat.1","all")["god"])

    async def test_visibility(self):
        await self.match()
        r=self.r
        r.update(display={"0":"self-tag","1":"other-tag"},
                 disclosure=dict(models="own",ask=False,tell=False))
        for target in (engine.prompt(r),self.view("seat.0")):
            self.assertIn("self-tag",str(target))
            self.assertNotIn("other-tag",str(target))
        self.assertNotIn("self-tag",str(self.view("god")))
        r["disclosure"]["models"]="all"
        self.assertIn("other-tag",str(self.view("watch")))
        r["disclosure"]["models"]="hidden"
        self.assertNotIn("self-tag",str(engine.prompt(r)))

    async def test_limited_handoff(self):
        await self.match()
        r=self.r
        r["seats"][0]["model"]="demo"
        model=dict(label="private-account",model="visible-id",protocol="openai",url="https://example.invalid")
        await self.app.command("host",dict(action="model",model=model))
        issue=dict(action="issue",shared=r["id"],role="director",options=[model["label"]])
        await self.app.command("host",issue)
        inv=self.app.invites
        token=inv.claim(inv.pending["director"][0])
        who=self.app.access(token,True)
        view=self.view(who)
        self.assertNotIn("options",self.view("god"))
        self.assertNotIn("private-account",str(view))
        self.assertNotIn("example.invalid",str(view))
        grant=view["options"][0]
        self.assertEqual(grant["model"],"visible-id")
        change=dict(action="directorBind",id=r["id"],revision=0,seat=0,step=0,scope="once",key=grant["key"])
        for invalid in (dict(id="other"),dict(key=model["label"]),dict(scope="default"),dict(seat=1)):
            with self.assertRaises(ValueError):
                await self.app.command(who,{**change,**invalid})
        await self.app.command(who,change)
        self.assertEqual(r["handoffs"][-1]["by"],"director")
        with self.assertRaises(ValueError):
            await self.app.command(who,change)
        self.app.commit_turn(r,{"target":7})
        self.assertEqual(r["seats"][0]["model"],"demo")
        await self.app.command("host",dict(action="revoke",shared=r["id"],role="director"))
        self.assertIsNone(self.app.access(token,True))
        self.assertFalse(inv.options)

    async def test_director_control(self):
        await self.match()
        r=self.r
        r["seats"][0]["model"]="demo"
        r["error"]="test"
        action=dict(id=r["id"],action="act",step=r["step"],value=dict(target=7))
        with self.assertRaises(ValueError):
            await self.app.command("god",action)
        await self.app.command("director",action)
        self.assertEqual(r["interventions"][0]["by"],"director")
        self.assertTrue(self.view("watch")["room"]["intervened"])
        self.assertNotIn("interventions",self.view("watch")["room"])
