import asyncio
import tempfile
import unittest
from unittest.mock import patch

import engine
import server
from test_polytable import setup


class Votes(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.app=server.Talk(self.tmp.name)
        self.club=self.app.directory.select("")["id"]
        await self.do("model",model=dict(label="fake",model="fake",protocol="openai",input_price=0,
                                        output_price=1000,url="https://example.invalid"))
        await self.do("limits",**{"global":{},"local":{"ballots":3}})
        cfg=setup()
        for seat in cfg["seats"]:
            seat["model"]="fake"
        self.key=(await self.do("create",setup=cfg))["id"]
        self.r=self.app.rooms[self.key]
        self.r.update(stage="vote",queue=[0,1,2],pending={})
        self.app.persist(self.r)

    async def do(self,action,**args):
        rev=self.app.directory.items[self.club]["revision"]
        return await self.app.command("host",dict(action=action,club=self.club,revision=rev,**args))

    async def asyncTearDown(self):
        await self.app.shutdown()
        self.tmp.cleanup()

    async def test_gap_resume(self):
        entered=asyncio.Event()
        requests=[]
        async def vote(m,msg,cap,diagnostic):
            j=len(requests)
            requests.append(msg)
            if j==2:
                entered.set()
            await asyncio.wait_for(entered.wait(),1)
            diagnostic.update(finish="stop",chars=12)
            return ('{}' if j==1 else '{"target":0,"memo":"只给本席"}',[2,3])
        with patch("providers.request",vote):
            await self.do("auto",id=self.key,step=0)
            await self.app.worker
        self.assertEqual(len(requests),3)
        self.assertNotIn("只给本席",str(requests))
        self.assertEqual(self.r["queue"],[1,2])
        self.assertEqual(self.r["pending"],{"0":-1})
        self.assertIn("补缺票",self.r["error"])
        self.assertNotIn("只给本席",str(engine.public_room(self.r,"host","all")))
        self.assertNotIn("只给本席",str(self.app.messages(self.r,1)))
        await self.app.shutdown()
        self.app=server.Talk(self.tmp.name)
        r=self.app.rooms[self.key]
        with patch("providers.request",return_value=('{"target":0}',[2,3])) as send:
            for step in (1,2):
                await self.do("step",id=self.key,step=step)
                await self.app.worker
            self.assertEqual(send.await_count,1)
        self.assertEqual((r["calls"],r["step"],r["stage"]),(4,3,"night"))
        self.assertEqual((await self.do("expenses"))["rows"][0]["calls"],4)
        self.assertEqual(sum("票型" in x["text"] for x in r["events"]),1)

    async def test_budget_pause(self):
        self.r["budget"]=1
        entered=asyncio.Event()
        async def stall(*args,**kw):
            entered.set()
            await asyncio.Event().wait()
        with patch("providers.request",stall):
            await self.do("auto",id=self.key,step=0)
            await asyncio.wait_for(entered.wait(),2)
            self.assertEqual(len(self.app.inflight),1)
            await self.do("pause",id=self.key)
        self.assertEqual(self.r["step"],0)
        self.assertFalse(self.app.inflight)
        self.assertTrue(self.r["unknown"])

    async def test_recovery_many(self):
        started=asyncio.Event()
        async def stall(*args,**kw):
            started.set()
            await asyncio.Event().wait()
        with patch("providers.request",stall):
            await self.do("auto",id=self.key,step=0)
            await asyncio.wait_for(started.wait(),2)
            self.assertEqual(self.r["calls"],3)
            await self.do("pause",id=self.key)
        for row in self.r["records"]:
            row.update(status="未完成")
        self.app.persist(self.r)
        await self.app.shutdown()
        self.app=server.Talk(self.tmp.name)
        r=self.app.rooms[self.key]
        self.assertTrue(all(x["status"]=="中断" for x in r["records"]))
        self.assertEqual((await self.do("expenses"))["rows"][0]["failed"],3)
