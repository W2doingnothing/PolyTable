import json
import tempfile
import unittest
from unittest.mock import patch
import characters
import engine
import server
from test_talk import fixture


class Rooms(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.app=server.Talk(self.tmp.name)

    async def asyncTearDown(self):
        await self.app.shutdown()
        self.tmp.cleanup()

    async def reopen(self):
        await self.app.shutdown()
        self.app=server.Talk(self.tmp.name)

    async def do(self,action,**kwargs):
        return await self.app.command("host",dict(action=action,**kwargs))

    async def create(self,cfg=None):
        return (await self.do("create",setup=cfg or fixture("wolf")))["id"]

    async def test_delete_scope_and_restart(self):
        await self.do("model",model=dict(label="local",model="sample",url="http://localhost",protocol="ollama"))
        seat=dict(name="原名",model="local",avatar=1,persona="保留")
        saved=await self.do("preset",seat=seat)
        cfg=fixture("wolf")
        cfg["seats"][0]={**seat,**saved}
        key,other=await self.create(cfg),await self.create(cfg)
        preview=await self.do("previewDelete",id=key)
        for access in ("watch","player"):
            for action in ("previewDelete","deleteRoom"):
                with self.assertRaises(ValueError):
                    await self.app.command(access,dict(action=action,id=key,confirm=preview["confirm"]))
        with self.assertRaises(ValueError):
            await self.do("deleteRoom",id=other,confirm=preview["confirm"])
        await self.do("previewDelete",id=key)
        await self.reopen()
        self.assertEqual(set(self.app.rooms),{key,other})
        with self.assertRaises(ValueError):
            await self.do("deleteRoom",id=key,confirm=preview["confirm"])
        for rid in (key,other):
            confirm=(await self.do("previewDelete",id=rid))["confirm"]
            await self.do("deleteRoom",id=rid,confirm=confirm)
            await self.reopen()
            self.assertNotIn(rid,self.app.rooms)
            self.assertIn("local",self.app.models)
            self.assertEqual(self.app.presets,[{**seat,**saved,"intro":""}])
        self.assertIsNone(self.app.snapshot("host","","self")["room"])
        self.assertEqual(self.app.db.execute("SELECT COUNT(*) FROM deletion_audit").fetchone()[0],2)

    async def test_delete_races_and_rollback(self):
        key=await self.create()
        confirm=(await self.do("previewDelete",id=key))["confirm"]
        self.app.active=key
        with self.assertRaises(ValueError):
            await self.do("deleteRoom",id=key,confirm=confirm)
        self.app.active=None
        self.app.share={"room":key}
        with self.assertRaises(ValueError):
            await self.do("previewDelete",id=key)
        self.app.share={}
        await self.do("end",id=key,step=0)
        with self.assertRaises(ValueError):
            await self.do("deleteRoom",id=key,confirm=confirm)
        confirm=(await self.do("previewDelete",id=key))["confirm"]
        self.app.db.execute("CREATE TABLE deletion_audit (unexpected TEXT)")
        with self.assertRaisesRegex(ValueError,"回滚"):
            await self.do("deleteRoom",id=key,confirm=confirm)
        self.assertIn(key,self.app.rooms)
        await self.reopen()
        self.assertIn(key,self.app.rooms)

    async def test_legacy_and_character_change(self):
        seats=fixture("wolf")["seats"]
        seat={**seats[0],"persona":"旧人设"}
        self.app.save("presets",[seat])
        rid=await self.create()
        r=self.app.rooms[rid]
        del r["memory"]
        r["seats"]=seats
        self.app.persist(r)
        await self.reopen()
        old=self.app.presets[0]
        self.assertEqual(old["persona"],"旧人设")
        self.assertNotIn("character",self.app.db.execute("SELECT body FROM data WHERE id='presets'").fetchone()[0])
        self.assertEqual(self.app.rooms[rid]["memory"],"arena")
        await self.do("preset",seat=dict(old,name="新名",intro="初次见面"))
        await self.reopen()
        self.assertEqual(len(self.app.presets),1)
        self.assertEqual(self.app.presets[0]["character"],old["character"])
        self.assertEqual(self.app.rooms[rid]["seats"][0]["name"],seat["name"])
        await self.do("model",model=dict(label="local",model="sample",url="http://localhost",protocol="ollama"))
        r=self.app.rooms[rid]
        engine.add(r,0,"公开短句")
        before=[e["text"] for e in r["events"]]
        for i in (0,1):
            await self.do("bind",id=rid,seat=i,model="local",step=0)
        self.assertEqual(before,[e["text"] for e in r["events"]])
        self.assertEqual(engine.public_room(r,"host")["events"][-1]["credit"],"demo")
        self.assertNotIn("credit",engine.public_room(r,"player")["events"][-1])
        self.assertNotEqual(r["seats"][0]["character"],r["seats"][1]["character"])
        with patch("providers.request",return_value=(json.dumps(dict(name="江月",intro="你好",avatar=3)),(1,2))):
            self.assertEqual((await self.do("suggest",model="local"))["name"],"江月")
        self.assertEqual(self.app.presets[0]["name"],"新名")

    async def test_private_memory_only_from_finished_games(self):
        rid=await self.create(dict(fixture("wolf"),memory="jianghu"))
        r=self.app.rooms[rid]
        r.update(winners=[0],conflicts=[[1,0]])
        engine.add(r,1,"不可转录",[1])
        engine.finish(r,"演练结算")
        self.app.persist(r)
        current=engine.create(dict(fixture("wolf"),memory="jianghu",seats=r["seats"]))
        current.update(stage="day",queue=[0,1])
        for _ in range(2):
            await self.reopen()
            history=characters.summarize(self.app.rooms,current,0)
            self.assertEqual(len(history),1)
            self.assertIn("敌对",history[0])
            self.assertNotIn("不可转录",str(engine.prompt(current,history)))
            self.assertNotIn("敌对",str(characters.summarize(self.app.rooms,current,1)))
            self.assertNotIn("敌对",str(engine.public_room(current,"watch","all")))
        current["memory"]="arena"
        self.assertEqual(characters.summarize(self.app.rooms,current,0),[])
        self.assertNotIn("敌对",str(engine.prompt(current,history)))
