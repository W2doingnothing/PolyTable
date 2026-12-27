"""Synthetic 0.2 storage and deterministic multiplayer scenarios."""
from copy import deepcopy
import json
from pathlib import Path
import random
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import characters
import clubs
import engine
import providers
import server
import werewolf


def setup(n=9):
    return dict(title="离线测试",mode="wolf",limit=500,seats=[
        dict(name=f"成员{i+1}",avatar=i%6,model="demo") for i in range(n)])


def play(r, target):
    engine.accept(r,dict(target=target))


class Multi(unittest.TestCase):
    def test_all_sizes(self):
        for n in (5,19):
            with self.assertRaises(ValueError):
                engine.create(setup(n))
        for n in range(6,19):
            for seed in range(8):
                with patch("engine.secrets.SystemRandom.shuffle",random.Random(seed).shuffle):
                    r=engine.create(setup(n))
                self.assertEqual(len(r["roles"]), n)
                self.assertEqual(len(engine.wolves(r)),n//3)
                while r["queue"] and r["step"]<500:
                    self.assertNotIn("pending",engine.public_room(r,"watch","all"))
                    engine.accept(r, providers.rehearsal(r))
                self.assertTrue(r["result"],(seed,n))

    def test_private_tie_and_hunter(self):
        with patch("engine.secrets.SystemRandom.shuffle"):
            r=engine.create(setup())
        for j in (7,8,6):
            play(r,j)
        self.assertEqual(set(engine.nomination(r,0)),{6,7,8})
        play(r,6)
        play(r,1)
        self.assertIn("刀口是 6", str(engine.prompt(r)))
        self.assertNotIn("刀口", str(engine.public_room(r,"watch","all")))
        self.assertNotIn("查验结果", str(engine.prompt(r)))
        play(r,0)
        self.assertEqual(r["stage"],"shot")
        play(r,2)
        self.assertNotIn(1,r["alive"])
        self.assertEqual(r["stage"],"farewell")
        engine.accept(r,{"text":"再见"})
        self.assertEqual(r["stage"],"day")

    def test_poison_and_guard(self):
        with patch("engine.secrets.SystemRandom.shuffle"):
            r=engine.create(setup(11))
        for j in [6,6,6,6,1]:
            play(r,j)
        save=deepcopy(r)
        play(save,1)
        self.assertNotIn(5,save["alive"])
        self.assertEqual(save["stage"],"shot")
        self.assertFalse(save["cure"])
        play(r,7)
        self.assertNotIn(5,r["alive"])
        self.assertNotEqual(r["stage"],"shot")
        self.assertFalse(r["poison"])
        engine.night(r)
        for j in [9,9,9]:
            play(r,j)
        self.assertNotIn(6,engine.nomination(r,r["queue"][0]))

    def test_edge_and_reveal(self):
        with patch("engine.secrets.SystemRandom.shuffle"):
            r=engine.create(setup(12))
        r.update(stage="vote",pending={"1":7})
        engine.settle(r,"vote")
        self.assertIn(7,r["alive"])
        self.assertEqual(engine.public_room(r,"watch")["seats"][7]["role"],"白痴")
        r["alive"]=[0,1,7,11]
        self.assertFalse(engine.check_win(r))
        r["alive"].remove(7)
        self.assertTrue(engine.check_win(r))
        self.assertEqual(r["result"],"狼人胜利")


class Storage(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.root=tempfile.TemporaryDirectory()
        self.path=Path(self.root.name)
        self.app=server.Talk(self.path)
        self.a=self.app.directory.select("")["id"]

    async def asyncTearDown(self):
        await self.app.shutdown()
        self.root.cleanup()

    async def reopen(self):
        await self.app.shutdown()
        self.app=server.Talk(self.path)

    async def cmd(self,action,group=None,**args):
        key=group or self.a
        return await self.app.command("host",dict(action=action,club=key,
            revision=self.app.directory.items[key]["revision"],**args))

    async def create(self,group=None,cfg=None):
        key=(await self.cmd("create",group,setup=cfg or setup()))["id"]
        return self.app.rooms[key]

    async def test_migrate_only_models_once(self):
        ref="c"*32
        old=self.path/clubs.LEGACY
        db=sqlite3.connect(old)
        with db:
            db.execute("CREATE TABLE data(id TEXT PRIMARY KEY,body TEXT)")
            clubs.store(db,"models",{"sample":dict(label="sample",url="http://localhost",protocol="ollama",
                        model="fake",ref=ref,unrecognized="discard")})
            clubs.store(db,"presets",[{"name":"discard"}])
            clubs.store(db,"old-room",{"secret":"discard"})
        db.close()
        original=old.read_bytes()
        preview=await self.cmd("previewImport")
        self.assertNotIn(ref,str(preview))
        await self.reopen()
        with self.assertRaises(ValueError):
            await self.cmd("importModels",confirm=preview["confirm"])
        with patch("providers.credential") as vault:
            preview=await self.cmd("previewImport")
            self.app.db.execute("CREATE TRIGGER fail BEFORE INSERT ON data BEGIN SELECT RAISE(ABORT,'busy'); END")
            with self.assertRaises(sqlite3.Error):
                await self.cmd("importModels",confirm=preview["confirm"])
            self.assertFalse(self.app.models)
            self.assertTrue(self.app.directory.can_import())
            self.app.db.execute("DROP TRIGGER fail")
            preview=await self.cmd("previewImport")
            await self.cmd("importModels",confirm=preview["confirm"])
            await self.reopen()
            self.assertFalse(self.app.rooms or self.app.presets)
            self.assertEqual(self.app.models["sample"]["ref"],ref)
            self.assertNotIn("discard",str(self.app.models))
            self.assertNotIn(ref,str(self.app.snapshot("host","","self")))
            with self.assertRaises(ValueError):
                await self.cmd("previewImport")
            await self.cmd("remove",label="sample")
            vault.assert_not_called()
        self.assertEqual(old.read_bytes(),original)

    async def test_club_isolation_and_delete(self):
        b=(await self.cmd("newClub",name="乙"))["club"]
        a1=await self.create()
        b1=await self.create(b)
        self.assertNotEqual(a1["seats"][0]["character"],b1["seats"][0]["character"])
        with self.assertRaises(ValueError):
            await self.create()
        with self.assertRaises(ValueError):
            await self.cmd("member",b,seat=a1["seats"][0])
        self.assertNotIn(a1["id"],str(self.app.snapshot("host",a1["id"],"self",b)))
        a1.update(winners=[0],conflicts=[[2,0]])
        engine.finish(a1,"模拟胜利")
        self.app.persist(a1)
        a2=await self.create(cfg=dict(setup(),seats=a1["seats"]))
        self.assertIn("敌对",str(characters.summarize(self.app.rooms,a2,0)))
        self.assertEqual(characters.summarize(self.app.rooms,b1,0),[])
        self.app.share={"room":a2["id"]}
        self.assertNotIn("clubs",self.app.snapshot("watch","","all",b))
        with self.assertRaises(ValueError):
            await self.cmd("previewClub")
        self.app.share={}
        for access in ("watch","player"):
            for action in ("newClub","member","create","previewClub","deleteClub","logo","previewImport","importModels"):
                with self.assertRaises(ValueError):
                    await self.app.command(access,dict(action=action,club=self.a))
        self.app.active=a2["id"]
        with self.assertRaises(ValueError):
            await self.cmd("previewClub")
        self.app.active=None
        nonce=(await self.cmd("previewClub"))["confirm"]
        with self.assertRaises(ValueError):
            await self.cmd("deleteClub",b,confirm=nonce)
        nonce=(await self.cmd("previewClub"))["confirm"]
        self.app.db.execute("CREATE TRIGGER abort_delete BEFORE DELETE ON clubs BEGIN SELECT RAISE(ABORT,'busy'); END")
        with self.assertRaises(sqlite3.Error):
            await self.cmd("deleteClub",confirm=nonce)
        self.app.db.execute("DROP TRIGGER abort_delete")
        await self.reopen()
        self.assertEqual(len(self.app.rooms),3)
        nonce=(await self.cmd("previewClub"))["confirm"]
        await self.cmd("deleteClub",confirm=nonce)
        await self.reopen()
        self.assertEqual(list(self.app.rooms),[b1["id"]])
        nonce=(await self.cmd("previewClub",b))["confirm"]
        await self.cmd("deleteClub",b,confirm=nonce)
        await self.reopen()
        self.assertFalse(self.app.rooms)
        self.assertEqual(len(self.app.directory.items),1)

    async def test_cross_game_record_is_room_local(self):
        wolf=await self.create()
        wolf["winners"]=[0]
        engine.finish(wolf,"模拟结算")
        self.app.persist(wolf)
        cards=await self.create(cfg=dict(setup(),mode="clash",seats=wolf["seats"][:3]))
        self.assertEqual(characters.summarize(self.app.rooms,cards,0),["狼人杀 · 胜"])
        cards["winners"]=[1]
        engine.finish(cards,"模拟结算")
        self.app.persist(cards)
        cid=cards["seats"][0]["character"]
        other=(await self.cmd("newClub",name="客房"))["club"]
        await self.create(other)
        await self.reopen()
        def scores(group):
            return self.app.snapshot("host","","self",group)["standings"]
        self.assertEqual(scores(self.a)[cid],dict(wolf=dict(wins=1,games=1),clash=dict(wins=0,games=1)))
        self.assertFalse(scores(other))
        preview=await self.cmd("previewDelete",id=wolf["id"])
        await self.cmd("deleteRoom",id=wolf["id"],confirm=preview["confirm"])
        self.assertEqual(list(scores(self.a)[cid]),["clash"])

    async def test_activation_and_shortcut(self):
        seat=setup()["seats"][0]
        await self.cmd("member",seat=seat,active=False)
        await self.reopen()
        g=self.app.directory.items[self.a]
        saved=g["members"][0]
        self.assertEqual(g["inactive"],[saved["character"]])
        cfg=setup()
        cfg["seats"][0]=saved.copy()
        with self.assertRaises(ValueError):
            await self.create(cfg=cfg)
        await self.cmd("member",seat=saved,active=True)
        r=await self.create(cfg=cfg)
        with self.assertRaises(ValueError):
            await self.cmd("member",seat=saved,active=False)
        synced=[]
        self.app.shortcut=synced.append
        for access in ("watch","player"):
            with self.assertRaises(ValueError):
                await self.app.command(access,dict(action="shortcut",logo="A"))
        with self.assertRaises(ValueError):
            await self.cmd("shortcut",logo="B")
        await self.cmd("shortcut",logo="A")
        self.assertEqual(synced,["A"])
        r["records"].append({"status":"未完成"})
        self.app.persist(r)
        await self.reopen()
        self.assertEqual(self.app.rooms[r["id"]]["records"][-1]["status"],"中断")
        token=(await self.cmd("previewClub"))["confirm"]
        await self.cmd("deleteClub",confirm=token)
        self.assertFalse(self.app.rooms)

    async def test_resume_and_handoff(self):
        with patch("engine.secrets.SystemRandom.shuffle"):
            r=await self.create()
        for j in [6,6,6,1,0]:
            self.app.commit_turn(r,dict(target=j))
        self.assertEqual(r["stage"],"shot")
        await self.cmd("model",model=dict(label="fake",model="offline",url="http://localhost",protocol="ollama"))
        await self.cmd("bind",id=r["id"],step=r["step"],seat=5,model="fake",scope="once")
        await self.cmd("logo",logo="F")
        await self.reopen()
        self.assertEqual(self.app.directory.logo,"F")
        r=self.app.rooms[r["id"]]
        with self.assertRaises(ValueError):
            self.app.commit_turn(r,dict(target=6))
        self.assertEqual(r["seats"][5]["model"],"fake")
        self.app.commit_turn(r,dict(target=1))
        self.assertEqual(r["seats"][5]["model"],"demo")
        self.assertEqual(r["alive"],[1,2,3,4,6,7,8])
        await self.cmd("bind",id=r["id"],step=r["step"],seat=2,model="fake",scope="default")
        self.assertEqual(self.app.directory.items[self.a]["members"][2]["model"],"fake")
