import asyncio
import tempfile
import unittest
from unittest.mock import patch

import activities
import server
from test_polytable import setup


class Programs(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.app=server.Talk(self.tmp.name)
        self.club=self.app.directory.select("")["id"]
        for seat in setup(6)["seats"]:
            await self.do("member",seat=seat)
        self.ids=[x["character"] for x in self.group()["members"]]
        self.cfg=dict(activity="invite",pool=["clash","wolf"],mode="rotate",count=2,size=6,limit=500,
                      budget=0,minutes=1,interval=1,lineup=self.ids,reviews=True)

    def group(self):
        return self.app.directory.items[self.club]

    async def do(self,a,**kw):
        return await self.app.command("host",dict(action=a,club=self.club,
                                      revision=self.group()["revision"],**kw))

    async def asyncTearDown(self):
        await self.app.shutdown()
        self.tmp.cleanup()

    async def test_cycle(self):
        wait=asyncio.sleep
        async def fast(seconds):
            await wait(0)
        with patch("asyncio.sleep",fast):
            await self.do("plan",plan=self.cfg)
            await self.app.plans[self.club]
        g=self.group()
        p=g["plan"]
        self.assertEqual(p["state"],"已完成",p)
        self.assertEqual(len(p["rounds"]),2)
        self.assertEqual(len(self.app.rooms),2)
        self.assertEqual(len(g["journals"]),6)
        self.assertIn("提议",str(g["lobby"]))
        self.assertIn("报名",str(g["lobby"]))
        scores=p["scores"].copy()
        activities.settle(p,next(iter(self.app.rooms.values())))
        self.assertEqual(scores,p["scores"])
        self.assertEqual(len(p["rounds"]),2)
        self.assertFalse(self.app.plans)

    async def test_pause_and_reload(self):
        await self.do("plan",plan=dict(self.cfg,activity="series"))
        await asyncio.sleep(.08)
        self.assertTrue(self.app.plans)
        with self.assertRaises(ValueError):
            await self.do("previewClub")
        await self.do("pauseAll")
        self.assertFalse(self.app.plans)
        self.assertFalse(self.app.workers)
        await self.app.shutdown()
        self.app=server.Talk(self.tmp.name)
        self.assertFalse(self.app.plans)
        self.assertEqual(len(self.app.rooms),1)
        self.assertTrue(self.group()["plan"]["match"])

    async def test_rounds(self):
        league=dict(self.cfg,pool=["clash"],activity="series",contest="league")
        p=activities.new(self.group(),league)
        self.assertEqual(len(p["schedule"]),20)
        self.assertEqual(len({tuple(line) for line in p["schedule"]}),20)
        p=activities.new(self.group(),dict(league,contest="cup",lineup=self.ids[:5]))
        for i in range(2):
            ids=activities.select(p,"clash")
            r=dict(id=str(i),mode="clash",seats=[dict(character=c) for c in ids],
                   result="并列",winners=[0,1])
            activities.settle(p,r)
        self.assertEqual(len(p["remaining"]),1)

    async def test_privacy(self):
        await self.do("post",target=self.ids[0],private=True,text="仅指定人可见",respond=True)
        self.assertNotIn("仅指定人",str(activities.recall(self.group(),self.ids[1])))
        self.assertIn("仅指定人",str(activities.recall(self.group(),self.ids[0])))
        self.assertNotIn("仅指定人",str(activities.recall(self.group(),self.ids[0],private=False)))
        self.assertNotIn("仅指定人",str(self.app.snapshot("host","","self")))
        with self.assertRaises(ValueError):
            await self.app.command("watch",dict(action="meeting",club=self.club))
        await self.do("saveLineup",name="合作",lineup=self.ids)
        with self.assertRaises(ValueError):
            await self.do("saveLineup",name="冲突",lineup=self.ids*2)

    async def test_gm(self):
        g=self.group()
        await self.do("model",model=dict(label="gm",protocol="openai",url="https://example.invalid",model="m"))
        await self.do("organizer",model="gm")
        with patch.object(self.app,"auxiliary",side_effect=TimeoutError):
            self.assertFalse(await activities.gm(self.app,self.group(),"三方对阵"))
        self.assertTrue(self.group()["gm_log"])

    async def test_wait_on_refusal(self):
        async def reject(app,g,cid,task,fallback):
            return "拒绝" if fallback=="报名" else fallback
        with patch("activities.reply",reject):
            await self.do("plan",plan=self.cfg)
            await self.app.plans[self.club]
        self.assertIn("报名不足",self.group()["plan"]["state"])
        self.assertFalse(self.app.rooms)
