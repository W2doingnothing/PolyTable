import json
import tempfile
import unittest
from copy import deepcopy
from unittest.mock import patch

import clash
import engine
import providers
import server
from test_talk import fixture


def setup(human=-1):
    return dict(fixture(n=3,human=human),mode="clash")


class Rules(unittest.TestCase):
    def test_hit_guard_heal_eliminate_and_win(self):
        r=engine.create(setup())
        r.update(queue=[0,1,2],first_order=[0,1,2],hp=[2,3,3],
                 hands=[[clash.HEAL],[clash.GUARD],[clash.STRIKE]])
        engine.accept(r,{"target":1})
        self.assertEqual(r["hp"][0],3)
        for actor,card,who in [(1,clash.GUARD,1),(2,clash.STRIKE,1)]:
            choice=next(i for i,o in enumerate(clash.options(r),1) if o[:2]==(card,who))
            engine.accept(r,{"target":choice})
        self.assertEqual(r["hp"][1],3)
        self.assertFalse(r["blocked"][1])
        self.assertEqual(r["turn"],2)
        r["hp"]=[3,1,1]
        r["hands"][0]=[clash.STRIKE]
        engine.accept(r,{"target":1})
        self.assertEqual(r["alive"],[0,2])
        self.assertEqual(r["queue"],[2])
        r["hands"][2]=[clash.STRIKE]
        engine.accept(r,{"target":1})
        r["hands"][0]=[clash.STRIKE]
        engine.accept(r,{"target":1})
        self.assertEqual(r["winners"],[0])
        self.assertFalse(r["queue"])

    def test_games_finish_and_bad_input_does_not_mutate(self):
        for _ in range(60):
            r=engine.create(setup())
            before=deepcopy(r)
            with self.assertRaises(ValueError):
                engine.accept(r,{"target":99})
            self.assertEqual(r,before)
            while r["queue"]:
                self.assertIn(r["queue"][0],r["alive"])
                self.assertLess(r["step"],clash.ROUNDS*3)
                engine.accept(r,providers.rehearsal(r))
            self.assertTrue(r["winners"])
            self.assertTrue(r["result"])

    def test_hidden_hand(self):
        r=engine.create(setup(1))
        r.update(queue=[0,1,2],error="暂停")
        r["hands"][0]=["不可见手牌",clash.STRIKE]
        r["hands"][1]=["其他手牌"]
        self.assertNotIn("其他手牌",str(engine.prompt(r)))
        for role in ("watch","player","host"):
            self.assertNotIn("不可见手牌",str(engine.public_room(r,role,"all")))
        r["queue"]=[1,2]
        self.assertIn("其他手牌",str(engine.public_room(r,"player")))
        self.assertNotIn("其他手牌",str(engine.public_room(r,"watch")))


class Resume(unittest.IsolatedAsyncioTestCase):
    async def test_failure_reopen_retry_once(self):
        with tempfile.TemporaryDirectory() as folder:
            app=server.Talk(folder)
            try:
                await app.command("host",dict(action="model",model=dict(label="test",protocol="openai",
                        model="example",url="https://test.invalid")))
                cfg=setup()
                for s in cfg["seats"]:
                    s["model"]="test"
                rid=(await app.command("host",dict(action="create",setup=cfg)))["id"]
                r=app.rooms[rid]
                before=deepcopy(r)
                cmd=dict(action="step",step=0,id=rid)
                with patch("providers.request",return_value=("bad",(1,2))):
                    await app.command("host",cmd)
                    await app.worker
                await app.shutdown()
                app=server.Talk(folder)
                r=app.rooms[rid]
                for key in ("hands","queue","hp","damage","events","step"):
                    self.assertEqual(r[key],before[key])
                self.assertTrue(r["error"])
                with patch("providers.request",return_value=(json.dumps({"target":1}),(1,2))):
                    await app.command("host",cmd)
                    await app.worker
                self.assertEqual(sum(r["hp"]),8)
                self.assertEqual(r["step"],1)
                with self.assertRaises(ValueError):
                    await app.command("host",cmd)
                self.assertEqual(sum(r["hp"]),8)
            finally:
                await app.shutdown()
