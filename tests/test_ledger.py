"""Isolated competing rooms. No credentials or external I/O."""
import asyncio
import tempfile
import unittest
from unittest.mock import patch

import ledger
import server
from test_polytable import setup


class Meter(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.app=server.Talk(self.tmp.name)
        self.a=self.app.directory.select("")["id"]
        self.b=(await self.do("newClub",name="另一桌"))["club"]
        for name in ("main","other"):
            await self.do("model",model=dict(label=name,model=name,protocol="openai",
                url="https://example.invalid",input_price=0,output_price=1000,cny_per_usd=7))
        self.games=[]
        for club in (self.a,self.b):
            cfg=setup()
            for seat in cfg["seats"]:
                seat["model"]="main"
            rid=(await self.do("create",club,setup=cfg))["id"]
            self.games.append(self.app.rooms[rid])

    async def asyncTearDown(self):
        await self.app.shutdown()
        self.tmp.cleanup()

    async def do(self,action,key=None,**d):
        key=key or self.a
        return await self.app.command("host",dict(action=action,club=key,
            revision=self.app.directory.items[key]["revision"],**d))

    async def launch(self,r):
        await self.do("step",r["club"],id=r["id"],step=r["step"])
        return self.app.workers[r["id"]]

    async def test_compete(self):
        await self.do("limits",**{"global":{"money":1},"local":{}})
        entered=asyncio.Event()
        release=asyncio.Event()
        count=0
        async def held(*args,**kw):
            nonlocal count
            count+=1
            entered.set()
            await release.wait()
            return '{"target":0}',[10,700]
        a,b=self.games
        with patch("providers.request",held):
            task=await self.launch(a)
            await asyncio.wait_for(entered.wait(),2)
            await asyncio.wait_for(await self.launch(b),2)
            self.assertIn("预算不足",b["error"])
            self.assertEqual(count,1)
            self.assertEqual(b["calls"],0)
            self.assertEqual(self.app.running(),{a["id"]})
            release.set()
            await task
        await self.app.shutdown()
        self.app=server.Talk(self.tmp.name)
        report=await self.do("expenses")
        self.assertEqual(len(report["recent"]),1)
        totals=report["rows"][0]
        self.assertEqual((totals["failed"],totals["cny"]),(1,.7))
        self.assertAlmostEqual(totals["usd"],.1)
        self.assertNotIn("ref",report["recent"][0])
        with self.assertRaises(ValueError):
            await self.app.command("watch",dict(action="expenses",club=self.a))

    async def test_parallel_cancel(self):
        started=asyncio.Event()
        async def slow(*args,**kw):
            if len(self.app.inflight)==2:
                started.set()
            await asyncio.Event().wait()
        a,b=self.games
        with patch("providers.request",slow):
            await self.launch(a)
            await self.launch(b)
            await asyncio.wait_for(started.wait(),2)
            for r in self.games:
                with self.assertRaises(ValueError):
                    await self.do("previewClub",r["club"])
            await self.do("pause",id=a["id"])
            self.assertEqual(self.app.running(),{b["id"]})
            self.assertEqual(set(self.app.inflight),{b["id"]})
            await self.do("pause",self.b,id=b["id"])
        self.assertEqual((await self.do("expenses"))["rows"][0]["unknown"],2)
        await self.do("limits",**{"global":{"money":2},"local":{}})
        blocked=ledger.preflight(self.app.db,a,{"reserve":.1})
        self.assertIn("未知",blocked)
        self.assertFalse(self.app.running())

    async def test_fallback_and_archive(self):
        a=self.games[0]
        m=self.app.models["main"]
        m.update(backups=["other"],retries=1)
        attempts=[]
        async def fail(model,*args,**kw):
            attempts.append(model["label"])
            if model is m:
                return '{"target":-1}',[1,1]
            import werewolf
            target=next(iter(werewolf.options(a)))
            return '{"target":'+str(target)+'}',[1,2]
        with patch("providers.request",fail):
            await (await self.launch(a))
        self.assertEqual(attempts,["main","main","other"])
        self.assertEqual(a["step"],1)
        self.assertEqual(a["events"][-1]["credit"],"other")
        self.assertEqual(a["seats"][a["queue"][0]]["model"],"main")
        await self.do("limits",**{"global":{},"local":{"calls":3}})
        self.assertIn("本房",ledger.preflight(self.app.db,a,{}))
        with self.app.db:
            ledger.detach(self.app.db,a["id"])
        report=await self.do("expenses")
        self.assertEqual(report["rows"][0]["calls"],3)
        self.assertFalse(report["recent"])
        self.assertNotIn("other",str(report))

    async def test_auxiliary(self):
        await self.do("limits",**{"global":{"calls":1},"local":{}})
        with patch("providers.request",return_value=("ok",[2,1])) as post:
            await self.do("test",model=self.app.models["main"])
            with self.assertRaisesRegex(ValueError,"次数"):
                await self.do("suggest",model="main")
        self.assertEqual(post.await_count,1)
        report=await self.do("expenses")
        self.assertEqual(report["recent"][0]["purpose"],"连通性")
        self.assertIsNone(report["average"])

    async def test_model_limit(self):
        m=self.app.models["main"]
        m["model_limit"]=1
        self.assertFalse(ledger.capacity(self.app.db,m,{"a":m}))
        self.assertTrue(ledger.capacity(self.app.db,self.app.models["other"],{"a":m}))
