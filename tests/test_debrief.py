import json
import tempfile
import unittest
from unittest.mock import patch

import engine
import growth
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

    async def test_learn_and_recall(self):
        self.group["members"][0]["model"]="sim"
        cid,peer,other=[s["character"] for s in self.room["seats"][:3]]
        growth.book(self.group,peer)["changes"].append(dict(field="style",value="别人的私密资料"))
        sample=dict(note="核对票型",refs=[5],strategy="先听完",
                    impressions=[dict(seat=2,note="易被说服",trust=-1,refs=[5]),
                                 dict(seat=3,note="警觉",tag="老搭档",refs=[4])])
        args=dict(task="learn",seat=1,label="sim")
        with patch("providers.request") as request:
            q=await self.call("quote",task="learn")
            self.assertEqual(len(q["seats"]),9)
            request.assert_not_called()
            request.return_value=(json.dumps(sample),(123,456))
            await self.call("run",**args)
            prompt=str(request.call_args.args[1])
            for secret in ("别人的私密资料","秘密词","无关私信"):
                self.assertNotIn(secret,prompt)
            with self.assertRaises(ValueError):
                await self.call("run",**args)
            self.assertEqual(request.call_count,1)
        await self.app.shutdown()
        self.app=server.Talk(self.tmp.name)
        b=growth.book(self.group,cid)
        self.assertEqual([n["peer"] for n in b["notes"]],["",peer,other])
        self.group["members"][0]["model"]="demo"
        seats=list(reversed(self.room["seats"]))
        seats[-2]=dict(seats[-2],name="改名后")
        next_game=dict(self.room,seats=seats)
        recall=str(growth.recall(self.group,next_game,8))
        self.assertIn("改名后",recall)
        self.assertIn("核对票型",recall)
        self.assertNotIn("核对票型",str(growth.recall(self.group,next_game,7)))
        self.assertFalse(growth.recall(self.group,dict(next_game,club="other"),8))
        self.assertNotIn("核对票型",str(self.app.snapshot("host",self.mid,"all")))
        b["notes"][1]["locked"]=True
        with self.assertRaisesRegex(ValueError,"锁定"):
            await self.call("withdraw",seat=1)
        b["notes"][1]["locked"]=False
        await self.call("withdraw",seat=1)
        self.assertFalse(growth.book(self.group,cid)["notes"])
        await self.call("run",task="learn",seat=1,label="demo")
        self.assertEqual(len(growth.book(self.group,cid)["notes"]),1)

    async def test_invalid_impressions_and_resume(self):
        await self.call("run",task="learn",seat=1,label="demo")
        self.group["members"][1]["model"]="sim"
        with patch("providers.request") as request:
            for seat,ref in [(2,4),(0,4),(10,4),(1,99),(1,2)]:
                answer=dict(note="不落盘",refs=[1],impressions=[dict(note="异常",refs=[ref],seat=seat)])
                request.return_value=(json.dumps(answer),(12,34))
                with self.assertRaises(ValueError):
                    await self.call("run",task="learn",seat=2,label="sim")
                self.assertNotIn("不落盘",str(self.group))
            await self.call("settings",options=dict(relations=False))
            request.return_value=('{"note":"仅个人经验","refs":[4]}',(12,34))
            await self.call("run",task="learn",seat=2,label="sim")
        self.assertEqual((await self.call("quote",task="learn"))["seats"],list(range(3,10)))
        self.assertIn("仅个人经验",str(self.group))

    async def test_chat_privacy_and_limits(self):
        with self.assertRaises(ValueError):
            await self.call("post",text="未授权")
        self.room["seats"][1]["model"]="human"
        self.group["members"][0]["model"]="sim"
        cid=self.room["seats"][0]["character"]
        growth.edit(self.group,cid,dict(op="write",values=dict(note="私有印象"),importance=3))
        await self.call("settings",options=dict(exchange=True,turns=3))
        await self.call("post",text="请回应票型")
        q=await self.call("quote",task="discuss")
        self.assertEqual(q["seats"],[1,3])
        with self.assertRaises(ValueError):
            await self.call("quote",task="discuss",seat=2)
        args=dict(task="discuss",seat=1,label="sim")
        rev=self.group["revision"]
        with patch("providers.request") as request:
            request.side_effect=TimeoutError()
            with self.assertRaises(TimeoutError):
                await self.call("run",**args)
            self.assertEqual(self.group["revision"],rev)
            request.side_effect=None
            request.return_value=('{"text":"我误判了","refs":[5]}',(100,4))
            await self.call("run",**args)
            prompt=str(request.call_args.args[1])
            self.assertIn("请回应票型",prompt)
            for secret in ("私有印象","秘密词","无关私信"):
                self.assertNotIn(secret,prompt)
            with self.assertRaises(ValueError):
                await self.call("run",revision=rev,**args)
            self.assertEqual(request.call_count,2)
        self.assertNotIn("我误判了",str(self.app.snapshot("host",self.mid,"all")))
        self.assertNotIn("我误判了",str(self.group))
        await self.call("run",task="discuss",seat=0,label="demo")
        with self.assertRaisesRegex(ValueError,"上限"):
            await self.call("post",text="超限")
        await self.app.shutdown()
        self.app=server.Talk(self.tmp.name)
        self.assertEqual(len((await self.call())["state"]["lines"]),3)
        await self.call("undoLine",confirm=True)
        self.assertEqual(len((await self.call())["state"]["lines"]),2)
        self.group["review_scope"]="outcome"
        with self.assertRaises(ValueError):
            await self.call("quote",task="discuss")
        self.assertFalse((await self.call())["facts"]["table"])

    async def test_stale_and_rollback(self):
        self.group["presenter"]="sim"
        async def late(*args,**kwargs):
            self.app.rooms[self.mid]=dict(self.room)
            return '{"points":[{"text":"迟到","refs":[1]}]}',(10,10)
        with patch("providers.request",late),self.assertRaisesRegex(ValueError,"已丢弃"):
            await self.call("run")
        self.assertNotIn("迟到",str(self.room))
        self.group["presenter"]="demo"
        rev=self.group["revision"]
        with patch("clubs.store",side_effect=RuntimeError),self.assertRaises(RuntimeError):
            await self.call("run",task="learn",seat=1,label="demo")
        self.assertEqual(self.group["revision"],rev)
        self.assertNotIn("journals",self.group)
        await self.app.shutdown()
        self.app=server.Talk(self.tmp.name)
        self.assertNotIn("journals",self.group)
        self.assertFalse((await self.call())["state"])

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
