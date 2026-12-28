"""Frozen rules, elections and reproducible offline seating pairs."""
from collections import Counter
import json
import random
import unittest
from unittest.mock import patch

import engine
import providers
import sheriff
import werewolf as w
from test_polytable import setup, play


def match(n=12, **changes):
    with patch("engine.secrets.SystemRandom.shuffle"):
        return engine.create(setup(n),board=dict(w.recommendation(n),**changes))


def reopen(r):
    return json.loads(json.dumps(r))


def speeches(r):
    while r["stage"] in ("campaign","runoff","farewell"):
        engine.accept(r,{"text":"参选。"})


def varied(r,rng):
    # The pack knows its own allies. Other seats sample legal options only.
    actor=r["queue"][0]
    choices=engine.nomination(r,actor)
    if not choices:
        return providers.rehearsal(r)
    if actor in w.wolves(r) and r["stage"] in ("night","vote","revote"):
        others=[j for j in choices if j and j-1 not in w.wolves(r)]
        if others:
            return {"target":min(others)}
    return {"target":rng.choice(choices)}


def paired(n, pairs, varied_choices=False, **flags):
    stats=Counter()
    for seed in range(pairs):
        for shift in (0,1):
            def shuffle(_,items):
                random.Random(seed).shuffle(items)
                items[:]=items[shift:]+items[:shift]
            with patch("engine.secrets.SystemRandom.shuffle",shuffle):
                r=engine.create(setup(n),board=dict(w.recommendation(n),**flags))
            rng=random.Random(seed)
            while r["queue"] and r["step"]<500:
                engine.accept(r,varied(r,rng) if varied_choices else providers.rehearsal(r))
            stats[r["result"] or "暂停"]+=1
            stats["轮"]+=r["turn"]
            stats["步"]+=r["step"]
    return stats


class Boards(unittest.TestCase):
    def test_pairs(self):
        for n in range(6,19):
            self.assertFalse(paired(n,4)["暂停"],n)

    def test_mixed_choices(self):
        for n in (6,9,12,18):
            self.assertFalse(paired(n,4,True)["暂停"],n)

    def test_rules(self):
        for flags in (dict(gods=[w.SEER]*4),dict(special=w.WHITE,explode=False),
                      dict(wolves=6,civilians=2),dict(civilians=1),dict(win="错误"),
                      dict(size=12.0),dict(gods=[],civilians=8),dict(overlap=1)):
            with self.assertRaises(ValueError):
                match(**flags)
        with self.assertRaises(ValueError):
            match(6, sheriff=True)
        for win,alive,end in ((w.CITY,[0,4],False),(w.CITY,[0],True),
                              (w.EDGE,[0,1,4,9],False),(w.EDGE,[0,9],True),
                              (w.EDGE,[0,4],True),(w.EDGE,[],True)):
            r=match(win=win)
            r.update(alive=alive)
            self.assertEqual(w.check_win(r),end)

    def test_dawn_transfer(self):
        r=match()
        for choice in (10,10,10,10,1,0):
            play(r,choice)
        self.assertEqual(r["stage"],"signup")
        for i in range(12):
            public=engine.public_room(reopen(r),"watch","all")
            self.assertEqual(public["next"],-1)
            self.assertTrue(all(s["alive"] for s in public["seats"]))
            self.assertNotIn("天亮了",str(public))
            self.assertNotIn("sealed",str(public))
            play(r,int(i==9))
        speeches(r)
        play(r,0)
        self.assertEqual((r["stage"],r["queue"]),("badge",[9]))
        self.assertNotIn("sealed",r)
        r=reopen(r)
        play(r,3)
        speeches(r)
        self.assertEqual(r["stage"],"direction")
        play(r,2)
        self.assertEqual((r["queue"][0],r["queue"][-1]),(1,2))
        self.assertNotIn(9,r["queue"])

    def test_election(self):
        for candidates in (0,2,12):
            r=match()
            sheriff.begin(r,[],"平安夜")
            for j in range(12):
                play(r,int(j<candidates))
            speeches(r)
            for j in range(candidates):
                play(r,0)
            if candidates==2:
                play(r,1)
                r=reopen(r)
                self.assertNotIn("票型",str(engine.public_room(r,"watch")["events"]))
                play(r,2)
                for _ in range(8):
                    play(r,0)
                self.assertEqual(r["stage"],"runoff")
                speeches(r)
                for _ in range(10):
                    play(r,0)
            self.assertEqual((r["stage"],r["sheriff"]),("day",None))

    def test_badge_and_votes(self):
        r=match()
        r.update(stage="vote",queue=[0,1],sheriff=0)
        play(r,10)
        play(r,11)
        self.assertNotIn(9,r["alive"])
        self.assertIn(10,r["alive"])
        r=match()
        r.update(stage="vote",queue=[0],sheriff=7)
        play(r,8)
        self.assertEqual((r["exposed"],r["stage"]),(7,"badge"))
        play(r,0)
        self.assertIsNone(r["sheriff"])

    def test_chain(self):
        r=match(special=w.KING)
        r.update(alive=[0,6,8,9])
        w.resolve(r,[6],"首夜","day")
        self.assertFalse(r["result"])
        r=reopen(r)
        play(r,1)
        r=reopen(r)
        self.assertEqual(r["queue"],[0])
        self.assertEqual(w.options(r).keys(),{0,9,10})
        play(r,9)
        self.assertEqual(r["result"],"好人胜利")
        r=match(special=w.KING)
        w.resolve(r,[0,6],"中毒","day",[0,6])
        self.assertNotEqual(r["stage"],"shot")

    def test_blast(self):
        r=match(special=w.WHITE)
        with self.assertRaises(ValueError):
            engine.accept(r,{"blast":7})
        r.update(stage="day",queue=[0,1])
        self.assertNotIn("blast",str(engine.public_room(r,"watch")))
        engine.accept(r,providers.decode(r,'{"blast":7}'))
        self.assertEqual(r["stage"],"night")
        self.assertFalse({0,6}.intersection(r["alive"]))
        self.assertEqual(r["turn"],2)

    def test_overlap(self):
        for overlap in (False,True):
            r=match(11,sheriff=False,overlap=overlap,self_save=True)
            for c in (5,5,5,5,1):
                play(r,c)
            self.assertIn(1,w.options(r))
            play(r,1)
            r=reopen(r)
            self.assertFalse(r["cure"])
            self.assertEqual(4 in r["alive"],overlap)
            self.assertEqual(r["last_guard"],4)


if __name__=="__main__":
    for count in range(6,19):
        print(count,dict(paired(count,32)))
    for special in ("",w.WHITE,w.KING):
        print(12,special,dict(paired(12,32,special=special,gods=[w.SEER,w.WITCH,w.HUNTER,w.GUARD])))
