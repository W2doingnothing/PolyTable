"""Temporary room fixtures and synthetic messages only."""
import asyncio
import base64
import json
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import httpx

import billing
import clubs
import completion
import engine
import portraits
import providers
import server
from test_polytable import setup


class Stream(httpx.AsyncByteStream):
    def __init__(self, frames):
        self.frames=frames

    async def __aiter__(self):
        for item in self.frames:
            yield ("data: "+json.dumps(item)+"\n\n").encode()
        # A provider can finish the choice and leave the connection open.
        await asyncio.Event().wait()


class Table(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.folder=tempfile.TemporaryDirectory()
        self.app=server.Talk(self.folder.name)
        self.club=self.app.directory.select("")["id"]

    async def asyncTearDown(self):
        await self.app.shutdown()
        self.folder.cleanup()

    async def reopen(self):
        await self.app.shutdown()
        self.app=server.Talk(self.folder.name)

    async def cmd(self, action, **d):
        club=d.pop("club",self.club)
        return await self.app.command("host",dict(action=action,club=club,
            revision=self.app.directory.items[club]["revision"],**d))

    async def match(self,cfg):
        return self.app.rooms[(await self.cmd("create",setup=cfg))["id"]]

    async def test_shuffle_stable_reopen_both_games(self):
        for n in (6,9,18,3):
            cfg=setup(n)
            if n==3:
                cfg["mode"]="clash"
            cfg["seats"][0]["model"]="human"
            for i,s in enumerate(cfg["seats"]):
                s["name"]=f"m{n}-{i}"
            cfg["shuffle"]=True
            r=await self.match(cfg)
            crew=self.app.directory.items[self.club]["members"][-n:]
            self.assertEqual([s["name"] for s in crew],[s["name"] for s in cfg["seats"]])
            for _ in range(3):
                old=r["seats"]
                await self.cmd("end",id=r["id"],step=r["step"])
                await self.reopen()
                r=await self.match(dict(cfg,seats=crew))
                self.assertTrue(all(a["character"]!=b["character"] for a,b in zip(old,r["seats"])))
                self.assertEqual(r["seats"][r["human"]],crew[0])
                self.assertCountEqual(r["seats"],crew)
                await self.reopen()
                self.assertEqual(self.app.rooms[r["id"]]["seats"],r["seats"])
            await self.cmd("end",id=r["id"],step=r["step"])
            manual=await self.match(dict(cfg,seats=crew,shuffle=False))
            self.assertEqual(manual["seats"],crew)
            await self.cmd("end",id=manual["id"],step=0)

    def test_one_or_many_fixed_positions(self):
        crew=[dict(character=i+1) for i in range(9)]
        for order in (crew,crew[:1]+crew[2:]+crew[1:2],crew[3:]+[dict(character=11)]):
            with patch("clubs.secrets.SystemRandom.shuffle"):
                indexes=clubs.seat_order(order,crew)
            self.assertCountEqual(indexes,range(len(order)))
            self.assertTrue(all(crew[i]!=order[j] for i,j in enumerate(indexes)))

    def test_abstain_private_and_counted(self):
        for n in range(6,19):
            for stage in ("vote","revote"):
                r=engine.create(setup(n))
                r.update(stage=stage,queue=list(range(n if stage=="vote" else n-2)),
                         tied=[] if stage=="vote" else [n-2,n-1],human=0)
                count=len(r["queue"])
                self.assertEqual(engine.public_room(r,"player")["task"]["choices"][0],"弃票")
                self.assertIn("弃票",str(engine.prompt(r)))
                with self.assertRaises(ValueError):
                    engine.accept(r,{})
                for i in range(count):
                    self.assertNotIn("→ 弃票",str(engine.public_room(r,"watch")))
                    engine.accept(r,providers.decode(r,'{"target":0}'))
                self.assertEqual(r["alive"],list(range(n)))
                self.assertEqual(r["stage"],"night")
                self.assertFalse(r["conflicts"])
                self.assertEqual(str(engine.visible(r)).count("→ 弃票"),count)
        with patch("engine.secrets.SystemRandom.shuffle"):
            r=engine.create(setup())
        r.update(stage="vote",queue=list(range(9)))
        for target in [0]*8+[1]:
            engine.accept(r,{"target":target})
        self.assertNotIn(0,r["alive"])

    async def test_portrait_isolation_rollback_and_revocation(self):
        pixels=base64.b64encode(bytes([10,30,90,255])*portraits.SIDE**2).decode()
        for bad in ("bad","",pixels[:-4]):
            with self.assertRaises(ValueError):
                await self.cmd("addPortrait",name="样例",pixels=bad)
        for access in ("watch","player"):
            with self.assertRaises(ValueError):
                await self.app.command(access,dict(action="addPortrait",name="样例",pixels=pixels))
        avatar=(await self.cmd("addPortrait",name="样例",pixels=pixels))["avatar"]
        await self.cmd("addPortrait",name="未使用",pixels=pixels)
        with self.assertRaises(ValueError):
            await self.cmd("addPortrait",name="样例",pixels=pixels)
        cfg=setup()
        cfg["seats"][1]["avatar"]=avatar
        other=(await self.cmd("newClub",name="乙"))["club"]
        with self.assertRaises(ValueError):
            await self.cmd("create",club=other,setup=cfg)
        with self.assertRaises(ValueError):
            await self.cmd("member",club=other,seat=cfg["seats"][1])
        with self.assertRaises(ValueError):
            engine.create(cfg)
        r=await self.match(cfg)
        await self.reopen()
        self.assertEqual(len(self.app.portrait_images("host",self.club)),2)
        self.assertFalse(self.app.portrait_images("host",other))
        self.app.share=dict(room=r["id"])
        self.app.codes={"sample":"watch"}
        api=server.make_app(self.app,True,"https://test")
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=api),base_url="https://test") as c:
            c.headers["authorization"]="Bearer sample"
            reply=await c.get("/api/portraits",params={"club":other})
            self.assertEqual(list(reply.json()),[str(avatar)])
            self.assertTrue(reply.json()[str(avatar)].startswith("data:image/png;base64,iVBOR"))
            self.app.codes.clear()
            self.assertEqual((await c.get("/api/portraits")).status_code,401)
        self.app.share={}
        preview=await self.cmd("previewClub")
        self.app.db.execute("CREATE TRIGGER deny BEFORE DELETE ON clubs BEGIN SELECT RAISE(ABORT,'test'); END")
        with self.assertRaises(sqlite3.Error):
            await self.cmd("deleteClub",confirm=preview["confirm"])
        self.assertEqual(len(self.app.portrait_images("host",self.club)),2)
        self.app.db.execute("DROP TRIGGER deny")
        await self.cmd("deleteClub",confirm=(await self.cmd("previewClub"))["confirm"])
        self.assertFalse(portraits.catalog(self.app.db,self.club))
        self.assertFalse(self.app.db.execute("PRAGMA foreign_key_check").fetchall())

    async def test_completion_tail_requires_finished_choice(self):
        choice=dict(delta=dict(content='{"target":0}'),finish_reason="stop")
        usage=dict(prompt_tokens=28,completion_tokens=6)
        cases=[[dict(choices=[choice],usage=usage)],
               [dict(choices=[choice]),dict(choices=[],usage=usage)],
               [dict(message=choice["delta"],done=True,prompt_eval_count=28,eval_count=6)]]
        for i,frames in enumerate(cases):
            d={"terminal":False}
            value=await asyncio.wait_for(completion.read(httpx.Response(200,stream=Stream(frames)),True,i==2,d),1)
            self.assertEqual(value,('{"target":0}',(28,6)))
        with self.assertRaises(TimeoutError):
            bad=[dict(choices=[dict(choice,finish_reason=None)],usage=usage)]
            await asyncio.wait_for(completion.read(httpx.Response(200,stream=Stream(bad)),True,False,{"terminal":False}),.05)

    async def test_hunter_timeout_and_one_step_handoff(self):
        cfg=setup()
        with patch("engine.secrets.SystemRandom.shuffle"):
            r=await self.match(cfg)
        for j in (6,6,6,1,0):
            self.app.commit_turn(r,dict(target=j))
        self.assertEqual(r["stage"],"shot")
        for i in range(24):
            engine.add(r,i%9,"合成记录"*75)
        engine.add(r,-1,"private-sentinel",[0])
        req=engine.prompt(r)
        self.assertNotIn("private-sentinel",str(req))
        self.assertLess(len(str(req)),5000)
        self.assertIn("不开枪",str(req))
        await self.cmd("model",model=dict(label="slow",protocol="openai",model="sample",
                                        url="https://test.invalid",input_price=1,output_price=2))
        key=dict(id=r["id"],step=r["step"])
        await self.cmd("bind",**key,seat=5,model="slow",scope="once")
        await self.cmd("bind",**key,seat=5,scope="restore")
        self.assertEqual(r["seats"][5]["model"],"demo")
        await self.cmd("bind",**key,seat=5,model="slow",scope="once")
        with self.assertRaises(ValueError):
            await self.cmd("bind",**key,seat=5,model="slow",current="demo")
        async def slow(*args,diagnostic):
            diagnostic.update(http=200,headers_ms=20)
            await asyncio.Event().wait()
        with patch("server.MODEL_TIMEOUT",.05), patch("providers.request",slow):
            await self.cmd("step",**key)
            await self.app.worker
        await self.reopen()
        r=self.app.rooms[key["id"]]
        self.assertIn("等待首段正文",r["error"])
        self.assertEqual(r["stage"],"shot")
        self.assertEqual(r["queue"],[5])
        self.assertEqual(r["seats"][5]["model"],"slow")
        self.assertNotIn("timing",engine.public_room(r,"watch"))
        self.assertNotIn("temporary",engine.public_room(r,"player"))
        self.assertEqual(engine.public_room(r,"host")["timing"]["headers_ms"],20)
        with patch("providers.request",return_value=('{"target":1}',(80,4))) as post:
            await self.cmd("step",**key)
            await self.app.worker
            post.assert_awaited_once()
        self.assertEqual(r["seats"][5]["model"],"demo")
        self.assertEqual(r["step"],key["step"]+1)
        self.assertEqual(r["calls"],2)
        self.assertNotIn(0,r["alive"])
        self.assertEqual(sum("猎人带走" in e["text"] for e in r["events"]),1)
        with self.assertRaises(ValueError):
            await self.cmd("step",**key)

    async def test_pricing_before_request_and_retry(self):
        model=dict(label="usd",model="budget",protocol="openai",url="https://test.invalid",
                   currency="USD",input_price=3,output_price=5)
        await self.cmd("model",model=model)
        cfg=setup()
        cfg.update(budget=.000001)
        for s in cfg["seats"]:
            s["model"]="usd"
        with self.assertRaisesRegex(ValueError,"汇率"):
            await self.match(cfg)
        await self.cmd("model",model=dict(model,cny_per_usd=7))
        r=await self.match(cfg)
        key=dict(id=r["id"],step=r["step"])
        with patch("providers.request") as post:
            await self.cmd("step",**key)
            await self.app.worker
            post.assert_not_awaited()
        self.assertIn("预留",r["error"])
        self.assertEqual((r["calls"],r["records"]),(0,[]))
        await self.cmd("limit",**key,limit=100,budget=1)
        async def counted_error(*args,diagnostic):
            self.assertGreater(r["records"][-1]["reserve"],0)
            diagnostic.update(reported=(10,2))
            raise ValueError("模拟无正文")
        with patch("providers.request",counted_error):
            await self.cmd("step",**key)
            await self.app.worker
        self.assertAlmostEqual(r["cost"],.00028)
        self.assertEqual(r["tokens"],12)
        self.assertEqual(billing.summary(r)["held"],0)
        await self.cmd("model",model=dict(model,cny_per_usd=8))
        answer=json.dumps(providers.rehearsal(r))
        with patch("providers.request",return_value=(answer,(10,2))):
            await self.cmd("step",**key)
            await self.app.worker
        await self.reopen()
        r=self.app.rooms[key["id"]]
        self.assertAlmostEqual(r["cost"],.0006)
        self.assertAlmostEqual(billing.summary(r)["usd"],.00008)
        self.assertEqual(r["calls"],2)
        self.assertEqual([e["price"]["fx"] for e in r["records"]],[7,8])
        self.assertEqual(r["step"],1)
        self.assertNotIn("meter",engine.public_room(r,"watch"))

    async def test_potion_and_chain_reopen(self):
        import werewolf as w
        cfg=dict(setup(12),board=dict(w.recommendation(12),special=w.KING,sheriff=False))
        with patch("engine.secrets.SystemRandom.shuffle"):
            r=await self.match(cfg)
        rid=r["id"]
        for target in (7,7,7,7,1,12):
            self.app.commit_turn(r,dict(target=target))
        await self.cmd("model",model=dict(label="relay",protocol="openai",model="fixture",
                      url="https://test.invalid",input_price=1,output_price=2))
        for seat,target in ((6,1),(0,9)):
            await self.reopen()
            r=self.app.rooms[rid]
            self.assertFalse(r["poison"])
            self.assertEqual((r["stage"],r["queue"]),("shot",[seat]))
            self.assertNotIn(10,r["alive"])
            key=dict(id=rid,step=r["step"])
            await self.cmd("bind",**key,seat=seat,model="relay",scope="once")
            with patch("providers.request",return_value=(json.dumps(dict(target=target)),(9,2))) as request:
                await self.cmd("step",**key)
                await self.app.worker
                request.assert_awaited_once()
            self.assertEqual(r["seats"][seat]["model"],"demo")
            with self.assertRaises(ValueError):
                await self.cmd("step",**key)
        await self.reopen()
        r=self.app.rooms[rid]
        self.assertEqual((r["calls"],len(r["records"])),(2,2))
        self.assertAlmostEqual(r["cost"],.000026)
        self.assertEqual(set(range(12))-set(r["alive"]),{0,6,8,10})
        facts=[e["cue"]["kind"] for e in engine.visible(r,god=True) if "cue" in e]
        self.assertEqual((facts.count("poison"),facts.count("shot")),(1,2))
        self.assertNotIn("poison",str(engine.visible(r)))
