import json
import tempfile
import unittest
from unittest.mock import patch

import httpx

from server import Talk
import providers


class Integration(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.app=Talk(self.tmp.name)
        self.vault={}
        self.requests=[]
        self.label="CloseAI · first"
        self.profile=dict(label=self.label,protocol="closeai",url="https://api.openai-proxy.org/v1",model="first")
        client=httpx.AsyncClient
        def fake(*args,**kwargs):
            return client(transport=httpx.MockTransport(self.respond),**kwargs)
        for stub in (patch("providers.credential",self.keys),patch("providers.httpx.AsyncClient",fake)):
            stub.start()
            self.addCleanup(stub.stop)

    def keys(self,ref,value=None):
        if value is None:
            return self.vault.get(ref,"")
        if value:
            self.vault[ref]=value
        else:
            self.vault.pop(ref,None)

    async def asyncTearDown(self):
        await self.app.shutdown()
        self.tmp.cleanup()

    def respond(self,req):
        self.requests.append(req)
        if req.url.host=="locked.example":
            return httpx.Response(403,json={"error":"secret response"})
        if req.url.host=="plain.example":
            return httpx.Response(200,text="Not a JSON list")
        if req.url.path.endswith("/models"):
            return httpx.Response(200,json={"data":[{"id":"second"},{"id":"first"},{"id":"first"},{}]})
        if req.url.path.endswith("/tags"):
            return httpx.Response(200,json={"models":[{"name":"local:small"}]})
        obj={"choices":[{"delta":{"reasoning_content":"internal","content":"ok"}}],"usage":{"prompt_tokens":2,"completion_tokens":3}}
        return httpx.Response(200,text="data: "+json.dumps(obj)+"\n\ndata: [DONE]\n")

    async def test_closeai_batch_and_shared_credentials(self):
        result=await self.app.command("host",dict(action="catalog",model=self.profile,secret="fake-api"))
        self.assertEqual(result["ids"],["first","second"])
        self.assertEqual(str(self.requests[0].url),"https://api.openai-proxy.org/v1/models")
        self.assertEqual(self.requests[0].headers["authorization"],"Bearer fake-api")
        self.assertFalse(self.vault)
        out=await self.app.command("host",dict(action="model",model=self.profile,secret="fake-api",extra=["second"]))
        first,second=out["labels"]
        self.assertEqual(len(self.vault),1)
        await self.app.command("host",dict(action="remove",label=first))
        self.assertEqual(len(self.vault),1)
        await self.app.command("host",dict(action="model",source=second,model={**self.profile,"model":"gpt-5-example"}))
        self.assertNotIn("fake-api",str(self.app.snapshot("host","","self")))
        self.assertNotIn("fake-api",str(self.app.db.execute("select body from data").fetchall()))
        reply,usage=await providers.request(self.app.models[first],[],777)
        self.assertEqual((reply,usage),("ok",(2,3)))
        req=self.requests[-1]
        self.assertEqual(req.headers["authorization"],"Bearer fake-api")
        self.assertEqual(req.url.path,"/v1/chat/completions")
        self.assertEqual(json.loads(req.content)["max_completion_tokens"],777)
        await self.app.command("host",dict(action="remove",label=first))
        await self.app.command("host",dict(action="remove",label=second))
        self.assertFalse(self.vault)

    async def test_deepseek_direct(self):
        m=providers.config(dict(self.profile,protocol="deepseek",url="https://api.deepseek.com",model="deepseek-flash"))
        await providers.models(m,"test")
        self.assertEqual(str(self.requests[-1].url),"https://api.deepseek.com/models")
        for on in (True,False):
            await providers.request(dict(m,thinking=on),[],800,key="test")
            req=self.requests[-1]
            self.assertEqual(str(req.url),"https://api.deepseek.com/chat/completions")
            self.assertEqual(json.loads(req.content)["thinking"]["type"],"enabled" if on else "disabled")
        with self.assertRaises(ValueError):
            providers.config(dict(m,url="https://other.example"))

    async def test_no_credential_transfer(self):
        await self.app.command("host",dict(action="model",model=self.profile,secret="private"))
        for access in ("watch","player"):
            with self.assertRaises(ValueError):
                await self.app.command(access,dict(action="catalog",model=self.profile))
        for mode in ("catalog","test","model"):
            with self.assertRaises(ValueError):
                await self.app.command("host",dict(action=mode,source=self.label,
                    model=dict(self.profile,url="https://other.example/v1")))
        self.assertFalse(self.requests)
        with self.assertRaises(ValueError):
            await self.app.command("host",dict(action="model",model=self.profile,new=True,secret="other"))
        self.assertEqual(list(self.vault.values()),["private"])

    async def test_compatibility_and_errors(self):
        m=providers.config(dict(self.profile,url="https://locked.example/v1/chat/completions"))
        with self.assertRaisesRegex(ValueError,"403") as error:
            await providers.models(m,"test")
        self.assertNotIn("secret response",str(error.exception))
        m=providers.config(dict(self.profile,url="https://plain.example"))
        with self.assertRaisesRegex(ValueError,"手动填写模型 ID"):
            await providers.models(m,"test")
        self.assertEqual(str(self.requests[-1].url),"https://plain.example/v1/models")
        m=providers.config(dict(self.profile,protocol="ollama",url="http://127.0.0.1:11434"))
        self.assertEqual(await providers.models(m),["local:small"])
        self.assertEqual(self.requests[-1].url.path,"/api/tags")
        self.assertNotIn("Authorization",self.requests[-1].headers)
