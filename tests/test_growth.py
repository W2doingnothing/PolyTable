import json
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import engine
import growth
import server
from test_polytable import setup


class Growth(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.app=server.Talk(self.tmp.name)
        self.key=self.app.directory.select("")["id"]
        self.cid=""
        key=(await self.call("create",setup=setup()))["id"]
        r=self.app.rooms[key]
        self.source=key
        self.cid=r["seats"][0]["character"]
        self.peer=r["seats"][1]["character"]
        r.update(winners=[0,1],conflicts=[[0,1],[1,0]])
        engine.add(r,-1,"不能复盘的秘密",[0])
        engine.finish(r,"合成结算")
        self.app.persist(r)

    async def asyncTearDown(self):
        await self.app.shutdown()
        self.tmp.cleanup()

    async def call(self,action="journal",**values):
        g=self.app.directory.items[self.key]
        return await self.app.command("host",dict(action=action,club=self.key,
            revision=g["revision"],character=self.cid,**values))

    async def test_private(self):
        await self.call("editJournal",op="write",values={"note":"仅自己知道","tag":"冤家","trust":-2},
                        peer=self.peer,importance=5)
        d=await self.call()
        note=d["book"]["notes"][0]["id"]
        self.assertEqual(d["peers"][self.peer],dict(games=1,wins=1,against=1,by_me=1))
        g=self.app.directory.items[self.key]
        r=self.app.rooms[self.source]
        self.assertIn("仅自己知道",str(growth.recall(g,r,0)))
        self.assertNotIn("仅自己知道",str(growth.recall(g,r,1)))
        self.assertNotIn("仅自己知道",str(growth.recall(g,dict(r,club="other"),0)))
        self.assertNotIn("仅自己知道",str(self.app.snapshot("host","","all")))
        with self.assertRaises(ValueError):
            await self.app.command("director",dict(action="journal",club=self.key,character=self.cid))
        await self.call("editJournal",op="lock",key=note)
        with self.assertRaises(ValueError):
            await self.call("editJournal",op="remove",key=note)
        await self.call("editJournal",op="lock",key=note)
        await self.call("editJournal",op="remove",key=note)
        self.assertEqual((await self.call())["book"]["notes"],[])

    async def test_reflect_undo_revoke(self):
        await self.call("editJournal",op="profile",values={"style":"原文"},locks=["style"],every=1)
        g=self.app.directory.items[self.key]
        g["members"][0]["model"]="fake"
        self.app.models["fake"]={}
        async def fake(key,model,msg,*args,**kw):
            self.assertNotIn("不能复盘的秘密",str(msg))
            return json.dumps(dict(note="新评价",style="禁止覆盖",strategy="新打法"))
        with patch.object(self.app,"auxiliary",fake):
            for _ in range(2):
                await self.call("reflect",source=self.source,peer=self.peer)
        d=await self.call()
        self.assertEqual(len(d["book"]["notes"]),1)
        self.assertEqual(d["profile"],{"strategy":"新打法","style":"原文"})
        await self.call("editJournal",op="undo",key=d["book"]["changes"][-1]["id"])
        self.assertNotIn("strategy",(await self.call())["profile"])
        nonce=await self.call("previewDelete",id=self.source)
        with patch("ledger.detach",side_effect=sqlite3.OperationalError):
            with self.assertRaises(ValueError):
                await self.call("deleteRoom",id=self.source,confirm=nonce["confirm"])
        self.assertIn("新评价",str(await self.call()))
        nonce=await self.call("previewDelete",id=self.source)
        await self.call("deleteRoom",id=self.source,confirm=nonce["confirm"])
        await self.app.shutdown()
        self.app=server.Talk(self.tmp.name)
        d=await self.call()
        self.assertNotIn("新评价",str(d))
        self.assertEqual(d["profile"],{"style":"原文"})
        with self.assertRaises(ValueError):
            await self.call("reflect",source=self.source)

    async def test_stale(self):
        g=self.app.directory.items[self.key]
        g["members"][0]["model"]="fake"
        self.app.models["fake"]={}
        async def late(*args,**kw):
            await self.call("editJournal",op="profile",values={"identity":"保留"},locks=["identity"],every=1)
            return '{"note":"stale"}'
        with patch.object(self.app,"auxiliary",late):
            with self.assertRaisesRegex(ValueError,"迟到"):
                await self.call("reflect",source=self.source)
        self.assertNotIn("stale",str(await self.call()))
        self.assertEqual((await self.call())["profile"]["identity"],"保留")
