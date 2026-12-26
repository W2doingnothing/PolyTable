import asyncio
import json
import secrets
import tempfile
import unittest
from unittest.mock import patch
import httpx
import engine
import server
import providers


def fixture(mode="chat",human=-1,n=4):
    total={"chat":n,"debate":3,"wolf":6}[mode]
    return dict(title="测试议题",mode=mode,seats=[
        dict(name="成员"+str(i+1),avatar=i,model="human" if human==i else "demo")
        for i in range(total)])


def advance(r):
    engine.accept(r,providers.rehearsal(r))


class Rules(unittest.TestCase):
    def test_blind(self):
        r=engine.create(fixture())
        engine.accept(r,{"text":"独立论点"})
        self.assertNotIn("独立论点",str(engine.prompt(r)))
        self.assertEqual(engine.visible(r),[])
        for i in range(3):
            advance(r)
        self.assertEqual(len(engine.visible(r)),4)
        self.assertIn("独立论点",str(engine.prompt(r)))
        engine.prioritize(r,"@成员4")
        self.assertEqual(r["queue"][0],3)

    def test_debate(self):
        r=engine.create(fixture("debate"))
        for i in range(8):
            advance(r)
            self.assertEqual(len(r["events"]),2*((i+1)//2))
        self.assertNotIn("成员",str(engine.prompt(r)))
        bad=providers.rehearsal(r)
        for field,b in (("refs",[[2]*4]*2),("scores",[[99]*4]*2)):
            with self.assertRaises(ValueError):
                engine.accept(r,{**bad,field:b})
            self.assertFalse(r["result"])
        advance(r)
        self.assertEqual(r["step"],9)
        self.assertEqual(r["result"],"正方胜")

    def test_no_secrets_to_other_seats(self):
        with patch("engine.secrets.SystemRandom.shuffle"):
            r=engine.create(fixture("wolf",3))
        self.assertFalse(engine.public_room(r,"host","all")["god"])
        for n in [4,5]:
            engine.accept(r,dict(target=n,text="密谈哨兵"))
        self.assertNotIn("密谈哨兵",str(engine.prompt(r)))
        engine.accept(r,dict(target=1))
        self.assertIn("查验结果",str(engine.visible(r,2)))
        self.assertIn("密谈哨兵",str(engine.visible(r,1)))
        for mode in ("host","player","watch"):
            for view in ("all","0","2","self"):
                data=str(engine.public_room(r,mode,view))
                self.assertNotIn("密谈哨兵",data)
                self.assertNotIn("查验结果",data)
        while r["stage"]=="day":
            if r["queue"][0]==3:
                self.assertNotIn("查验结果",str(engine.prompt(r)))
            advance(r)
        n=len(r["events"])
        with self.assertRaises(ValueError):
            engine.accept(r,{"target":5})
        before=engine.visible(r)
        for t in [2,1,1,2]:
            engine.accept(r,{"target":t})
            self.assertEqual(len(r["events"]),n)
            self.assertEqual(engine.visible(r),before)
            self.assertNotIn(" → ",str(engine.prompt(r)))
            self.assertNotIn("pending",engine.public_room(r,"player"))
        engine.accept(r,{"target":3})
        self.assertEqual(r["stage"],"polar")
        advance(r)
        advance(r)
        self.assertEqual(r["stage"],"revote")
        self.assertEqual(r["queue"],[2,3,5])
        for i in range(3):
            engine.accept(r,{"target":1})
        self.assertEqual(r["stage"],"night")
        self.assertNotIn(0,r["alive"])

    def test_revote_and_wins(self):
        r=engine.create(fixture("wolf"))
        r.update(pending={"0":1,"2":0},tied=[0,1])
        engine.settle(r,"revote")
        self.assertEqual(len(r["alive"]),6)
        self.assertEqual(r["turn"],2)
        for outcome in ("狼人胜利","好人胜利"):
            r=engine.create(fixture("wolf"))
            r["alive"]=engine.wolves(r) if outcome=="狼人胜利" else [i for i in r["alive"] if i not in engine.wolves(r)]
            self.assertTrue(engine.check_win(r))
            self.assertEqual(r["result"],outcome)
        for _ in range(40):
            r=engine.create(fixture("wolf"))
            while r["queue"] and r["step"]<120:
                self.assertIn(r["queue"][0],r["alive"])
                advance(r)
            self.assertTrue(r["result"])


class Service(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.t=server.Talk(self.tmp.name)
        self.speed=patch("server.ORDER_DELAY",0)
        self.speed.start()

    async def asyncTearDown(self):
        self.speed.stop()
        await self.t.shutdown()
        self.tmp.cleanup()

    async def create(self,cfg):
        rid=(await self.t.command("host",dict(action="create",setup=cfg)))["id"]
        return self.t.rooms[rid]

    async def run_room(self,r):
        await self.t.command("host",dict(id=r["id"],step=r["step"],action="auto"))
        await self.t.worker

    async def test_roles_and_duplicates(self):
        r=await self.create(fixture("debate",0))
        self.t.share={"room":r["id"]}
        cmd=dict(id=r["id"],action="act",step=0,value={"text":"真人盲答"})
        with self.assertRaises(ValueError):
            await self.t.command("watch",cmd)
        await self.t.command("player",cmd)
        with self.assertRaises(ValueError):
            await self.t.command("host",cmd)
        self.assertNotIn("真人盲答",str(self.t.snapshot("watch","","all")))
        with self.assertRaises(ValueError):
            await self.t.command("player",dict(action="model"))
        await self.t.shutdown()
        self.t=server.Talk(self.tmp.name)
        r=self.t.rooms[r["id"]]
        self.assertEqual(r["queue"],[1])
        await self.run_room(r)
        self.assertEqual(len(r["events"]),2)
        self.assertEqual(r["queue"][0],0)

    async def test_limit_and_pause(self):
        r=await self.create({**fixture(),"limit":1})
        await self.run_room(r)
        self.assertEqual(r["calls"],1)
        self.assertTrue(r["error"])
        r["limit"]=60
        await self.t.command("host",dict(action="auto",id=r["id"],step=r["step"]))
        await asyncio.sleep(.01)
        await self.t.command("host",dict(action="pause",id=r["id"]))
        self.assertIsNone(self.t.active)
        self.assertEqual(r["step"],1)
        self.assertEqual(r["calls"],2)

    async def test_shared_support_is_idempotent(self):
        r=await self.create(fixture("debate"))
        self.t.share={"room":r["id"]}
        cmd=dict(id=r["id"],action="support",side=1)
        for access in ("player","host","player"):
            await self.t.command(access,cmd)
        self.assertEqual(self.t.snapshot("watch","","self")["room"]["support"],[0,2])
        await self.t.command("player",{**cmd,"side":0})
        self.assertEqual(self.t.snapshot("host",r["id"],"self")["room"]["support"],[1,1])
        self.assertNotIn("support",str(engine.prompt(r)))
        with self.assertRaises(ValueError):
            await self.t.command("watch",cmd)

    async def test_full_runs(self):
        with patch("providers.request",side_effect=AssertionError("unexpected remote call")):
            for mode in ("chat","debate","wolf"):
                r=await self.create(fixture(mode))
                def fast_action(game):
                    return providers.rehearsal(game)
                while r["queue"]:
                    engine.accept(r,fast_action(r))
                    self.assertLess(r["step"],150)
                self.assertTrue(r["result"])
                self.t.persist(r)
                if mode=="wolf":
                    self.assertTrue(engine.public_room(r,"host","all")["god"])
                    self.assertFalse(engine.public_room(r,"watch","all")["god"])
                    for i in range(6):
                        self.assertEqual(engine.public_room(r,"host",str(i))["events"],engine.visible(r,i))

    async def test_judge_failure(self):
        r=await self.create(fixture("debate"))
        for _ in range(8):
            advance(r)
        with patch("providers.rehearsal",return_value={}):
            await self.run_room(r)
        self.assertIn("待裁决",r["error"])
        self.assertEqual(r["calls"],2)
        self.assertFalse(r["result"])

    async def test_actual_http_and_streams(self):
        requests=[]
        async def handler(reader,writer):
            lines=(await reader.readuntil(b"\r\n\r\n")).decode()
            size=next(int(a.split(":")[1]) for a in lines.splitlines() if a.lower().startswith("content-length:"))
            data=json.loads(await reader.readexactly(size))
            requests.append(data)
            if "/api/chat" in lines:
                result='{"message":{"content":"ollama"},"done":true,"prompt_eval_count":10,"eval_count":2}'
            else:
                result='data: {"choices":[{"delta":{"content":"openai"}}],"usage":{"prompt_tokens":10,"completion_tokens":2}}\n\ndata: [DONE]\n'
            body=result.encode()
            writer.write(f"HTTP/1.1 200 OK\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode()+body)
            await writer.drain()
            writer.close()
        async with await asyncio.start_server(handler,"127.0.0.1",0) as fake:
            url="http://127.0.0.1:"+str(fake.sockets[0].getsockname()[1])
            cfg=fixture(n=3)
            cfg.update(rounds=2,local=True,budget=1)
            for i,protocol in enumerate(("openai","ollama","openai")):
                await self.t.command("host",dict(action="model",model=dict(protocol=protocol,label=protocol,
                    model="test",url=url,input_price=1,output_price=2)))
                cfg["seats"][i]["model"]=protocol
            r=await self.create(cfg)
            await self.run_room(r)
            self.assertTrue(r["result"],r["error"])
            self.assertEqual([e["text"] for e in r["events"][:3]],["openai","ollama","openai"])
            self.assertEqual(r["calls"],7)
            self.assertEqual(r["tokens"],84)
            self.assertAlmostEqual(r["cost"],.000098)
            self.assertNotIn("openai",str(requests[1]["messages"]))
            self.assertIn("openai",str(requests[3]["messages"]))

    async def test_auth(self):
        r=await self.create(fixture())
        self.t.share=dict(room=r["id"])
        self.t.codes={"test":"player"}
        app=server.make_app(self.t,True,"https://test")
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="https://test") as client:
            self.assertEqual((await client.get("/api/state")).status_code,401)
            self.assertEqual((await client.get("/api/state",headers={"Authorization":"Bearer "+self.t.owner})).status_code,401)
            res=await client.get("/api/state",headers={"Authorization":"Bearer test"})
            self.assertNotIn("models",res.json())
            self.assertNotIn("setup",res.json()["room"])
            self.t.codes.clear()
            self.assertEqual((await client.get("/api/state",headers={"Authorization":"Bearer test"})).status_code,401)
