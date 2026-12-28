import json
import tempfile
import unittest
from unittest.mock import patch

import engine
import ledger
import server
from test_polytable import setup


class Review(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.app=server.Talk(self.tmp.name)
        g=self.app.directory.select("")
        self.key=g["id"]
        self.mid=(await self.app.command("host",dict(action="create",setup=setup(),
                  club=self.key,revision=g["revision"])))["id"]
        r=self.room
        engine.add(r,1,"秘密词",[1],kind="propose",source=1,targets=[2])
        engine.add(r,0,"无关私信",[0])
        engine.add(r,2,"公开依据",kind="speech",source=2)
        engine.add(r,-1,"投票",kind="votes",votes=[[1,2,2],[2,-1,0]])
        r.update(winners=[0],pending={})
        engine.finish(r,"狼人胜利","合成")
        self.app.persist(r)
        self.app.models["sim"]=dict(model="m",label="sim",protocol="openai",
            input_price=1,output_price=2,url="http://127.0.0.1")

    @property
    def room(self):
        return self.app.rooms[self.mid]

    @property
    def group(self):
        return self.app.directory.items[self.key]

    async def call(self,op="read",access="host",**kw):
        payload=dict(action="debrief",id=self.mid,club=self.key,op=op,revision=self.group["revision"],
                     confirm=True,task="global")
        payload.update(kw)
        return await self.app.command(access,payload)

    async def asyncTearDown(self):
        await self.app.shutdown()
        self.tmp.cleanup()

    async def test_material(self):
        for access in ("director","watch","player"):
            with self.assertRaises(ValueError):
                await self.call(access=access)
        with self.assertRaises(ValueError):
            await self.call(club="other")
        facts=(await self.call())["facts"]
        self.assertIn("身份揭晓",str(facts))
        self.assertIn("提名 3号",str(facts))
        self.assertIn("2→3",str(facts))
        self.assertNotIn("秘密词",str(facts))
        await self.call("settings",options=dict(pack=True))
        facts=(await self.call())["facts"]
        self.assertIn("秘密词",str(facts))
        self.assertNotIn("无关私信",str(facts))
        await self.call("settings",options=dict(night=False,roles=False))
        self.assertNotIn("提名",str((await self.call())["facts"]))
        self.group["review_scope"]="outcome"
        self.assertEqual(len((await self.call())["facts"]["events"]),1)
        self.room["result"]="手动结束"
        with self.assertRaises(ValueError):
            await self.call()

    async def test_proof_and_budget(self):
        self.group["presenter"]="sim"
        await self.call("settings",options=dict(budget=0.000001))
        with patch("providers.request") as request:
            self.assertGreater((await self.call("quote"))["cost"],0)
            with self.assertRaisesRegex(ValueError,"额度"):
                await self.call("run")
            request.assert_not_called()
            await self.call("settings",options=dict(budget=1))
            request.return_value=('{"points":[{"text":"误判","refs":[99]}]}',(10,20))
            with self.assertRaisesRegex(ValueError,"引用"):
                await self.call("run")
            self.assertNotIn("points",(await self.call())["state"])
            request.return_value=('{"points":[{"text":"误判","refs":[2]}]}',(10,20))
            await self.call("run")
            self.assertAlmostEqual((await self.call())["spent"],0.0001)
            self.assertNotIn("误判",str(self.app.snapshot("host",self.mid,"all")))
            with self.assertRaises(ValueError):
                await self.call("run")
            self.assertEqual(request.call_count,2)
        await self.app.shutdown()
        self.app=server.Talk(self.tmp.name)
        self.assertIn("误判",str(await self.call()))
        await self.call("undo")
        self.assertNotIn("误判",str(await self.call()))
        ledger.detach(self.app.db,self.mid)
        self.assertEqual(ledger.review_total(self.app.db,self.mid),0)
