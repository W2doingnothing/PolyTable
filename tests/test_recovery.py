import asyncio
import json
import tempfile
import sqlite3
import unittest
from unittest.mock import patch

import httpx
import engine
import providers
import server
from test_talk import fixture


def response(text, stream=True, reason="stop", done=True):
    choice={"delta" if stream else "message":{"content":text,"reasoning_content":"hidden-thought"},
            "finish_reason":reason}
    obj={"choices":[choice],"usage":{"prompt_tokens":4,"completion_tokens":2}}
    if not stream:
        return httpx.Response(200,json=obj)
    return httpx.Response(200,text="data: "+json.dumps(obj)+"\n\n"+("data: [DONE]\n\n" if done else ""))


class Recovery(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.app=server.Talk(self.tmp.name)
        self.replies=[]
        client=httpx.AsyncClient
        def respond(req):
            return self.replies.pop(0)
        def mock(*args,**kwargs):
            return client(transport=httpx.MockTransport(respond),**kwargs)
        for stub in (patch("providers.httpx.AsyncClient",mock),patch("server.ORDER_DELAY",0)):
            stub.start()
            self.addCleanup(stub.stop)

    async def asyncTearDown(self):
        await self.app.shutdown()
        self.tmp.cleanup()

    async def setup_day(self,stream):
        cfg=fixture("wolf")
        await self.app.command("host",dict(action="model",model=dict(label="fixture",model="fixture",
            protocol="openai",url="https://test.invalid/v1",stream=stream,input_price=1,output_price=2)))
        for seat in cfg["seats"]:
            seat["model"]="fixture"
        rid=(await self.app.command("host",dict(action="create",setup=cfg)))["id"]
        r=self.app.rooms[rid]
        while r["stage"]=="night":
            engine.accept(r,providers.rehearsal(r))
        self.app.persist(r)
        return r

    async def run_turn(self,r,action="step"):
        await self.app.command("host",dict(action=action,id=r["id"],step=r["step"]))
        await self.app.worker

    async def test_short_then_empty_reload_retry(self):
        for stream in (False,True):
            with self.subTest(stream=stream):
                r=await self.setup_day(stream)
                first,second,*rest=r["queue"]
                step,n=r["step"],len(r["events"])
                self.replies=[response("短。",stream),response(None,stream),response("",stream)]
                await self.run_turn(r,"auto")
                self.assertEqual((r["step"],r["queue"]),(step+1,[second,*rest]))
                self.assertEqual([(e["seat"],e["text"]) for e in r["events"][n:]],[(first,"短。")])
                self.assertTrue(r["error"])
                self.assertEqual(len(r["records"]),2,r["error"])
                last=r["records"][-1]
                self.assertEqual((last["finish"],last["chars"],last["stream"]),("stop",0,stream))
                self.assertNotIn("hidden-thought",str(r))
                self.assertIn("无正文",r["error"])
                await self.app.shutdown()
                self.app=server.Talk(self.tmp.name)
                r=self.app.rooms[r["id"]]
                self.assertEqual(r["queue"][0],second)
                self.assertTrue(r["error"])
                self.replies=[response("好",stream)]
                await self.run_turn(r)
                self.assertEqual((r["step"],r["queue"]),(step+2,rest))
                self.assertEqual([e["text"] for e in r["events"][n:]],["短。","好"])
                self.assertEqual(r["calls"],3)
                with self.assertRaises(ValueError):
                    await self.app.command("host",dict(action="step",id=r["id"],step=step+1))
                self.assertFalse(r["error"])

    async def test_invalid_and_interrupted(self):
        r=await self.setup_day(True)
        before=json.dumps([r[k] for k in ("events","step","queue","alive","turn")])
        cases=[
            (response("partial",reason="length"),"截断"),
            (response("partial",reason=None,done=False),"中断"),
            (response("<think>private</think>"),"无正文"),
            (response(" ",reason="content_filter"),"过滤"),
            (httpx.Response(200,text="data: {oops\n\n"),"JSON"),
            (httpx.Response(400,json={"error":{"param":"max_tokens","message":"private"}}),"HTTP 400")]
        for reply,label in cases:
            self.replies=[reply]
            await self.run_turn(r)
            self.assertIn(label,r["error"])
            self.assertEqual(before,json.dumps([r[k] for k in ("events","step","queue","alive","turn")]))
            self.assertNotIn("private",str(r["records"])+r["error"])
        self.replies=[response([{"type":"reasoning","text":"secret"},{"type":"text","text":"嗯"}])]
        await self.run_turn(r)
        self.assertEqual(r["events"][-1]["text"],"嗯")
        self.assertEqual(r["records"][-1]["chars"],1)

    async def test_broken_transport_and_pause(self):
        r=await self.setup_day(True)
        before=list(r["queue"])
        with patch("providers.request",side_effect=httpx.ReadError("private")):
            await self.run_turn(r)
        self.assertIn("网络",r["error"])
        entered=asyncio.Event()
        async def waiting(*args,**kwargs):
            entered.set()
            await asyncio.sleep(60)
        with patch("providers.request",waiting):
            await self.app.command("host",dict(action="auto",id=r["id"],step=r["step"]))
            await asyncio.wait_for(entered.wait(),2)
            await self.app.command("host",dict(action="pause",id=r["id"]))
        self.assertIn("取消",r["error"])
        self.assertEqual(r["queue"],before)
        self.assertIsNone(self.app.active)
        self.assertEqual(r["records"][-1]["status"],"已取消")

    async def test_all_protocols(self):
        for protocol in ("closeai","openai","deepseek","ollama"):
            for stream in (True,False):
                model=dict(protocol=protocol,url="https://test.invalid",model="demo",stream=stream)
                diag={}
                if protocol=="ollama":
                    self.replies=[httpx.Response(200,json={"message":{"content":"字","thinking":"secret"},"done":True})]
                else:
                    self.replies=[response("字",stream)]
                text,_=await providers.request(model,[],500,key="fixture",diagnostic=diag)
                self.assertEqual(text,"字")
                self.assertNotIn("secret",str(diag))
                self.assertEqual((diag["stream"],diag["chars"]),(stream,1))

    async def test_wolf_protocol_full_game(self):
        r=await self.setup_day(True)
        while r["queue"]:
            self.assertLess(r["step"],120)
            action=providers.rehearsal(r)
            text=json.dumps(action) if "target" in action else "短"
            if "target" in action and not r["attempts"]:
                before=json.dumps([r["step"],r["events"],r["queue"],r["pending"],r["alive"]])
                self.replies=[response("not json")]
                await self.run_turn(r)
                self.assertIn("JSON",r["error"])
                self.assertEqual(before,json.dumps([r["step"],r["events"],r["queue"],r["pending"],r["alive"]]))
            self.replies=[response(text)]
            await self.run_turn(r)
            self.assertFalse(r["error"])
        self.assertIn(r["result"],("狼人胜利","好人胜利"))
    async def test_database_commit_failure(self):
        r=await self.setup_day(False)
        step,n=r["step"],len(r["events"])
        save=self.app.persist
        def fail_turn(candidate):
            if candidate["step"]!=step:
                raise sqlite3.OperationalError("fixture")
            save(candidate)
        self.replies=[response("确认",False)]
        with patch.object(self.app,"persist",fail_turn):
            await self.run_turn(r)
        self.assertEqual((r["step"],len(r["events"])),(step,n))
        self.assertIn("存档",r["error"])
        await self.app.shutdown()
        self.app=server.Talk(self.tmp.name)
        r=self.app.rooms[r["id"]]
        self.assertEqual((r["step"],len(r["events"])),(step,n))
        self.replies=[response("确认",False)]
        await self.run_turn(r)
        self.assertEqual((r["step"],len(r["events"])),(step+1,n+1))

    async def test_real_sse_disconnect_and_split_reasoning(self):
        class Disconnect(httpx.AsyncByteStream):
            async def __aiter__(self):
                yield b'data: {"choices":[{"delta":{"content":"partial"}}]}\n\n'
                raise httpx.RemoteProtocolError("private")
        r=await self.setup_day(True)
        prev=len(r["events"])
        self.replies=[httpx.Response(200,stream=Disconnect())]
        await self.run_turn(r)
        self.assertEqual(len(r["events"]),prev)
        self.assertTrue(r["records"][-1]["interrupted"])
        self.assertEqual(r["records"][-1]["chars"],7)
        self.replies=[httpx.Response(200,text="".join(
            "data: "+json.dumps({"choices":[{"delta":{"content":part}}]})+"\n\n"
            for part in ("<thi","nk>private","</think>嗯"))+"data: [DONE]\n\n")]
        await self.run_turn(r)
        self.assertEqual(r["events"][-1]["text"],"嗯")
        self.assertNotIn("private",str(r["records"]))
