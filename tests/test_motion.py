"""Projected facts used by the wolf stage, with synthetic fixed seats only."""
import unittest

import engine
from test_boards import match, play, reopen


def cues(r,who="watch"):
    return [e["cue"] for e in engine.public_room(r,who)["events"] if "cue" in e]


class Motion(unittest.TestCase):
    def test_weights_and_secrecy(self):
        r=match(9,sheriff=True)
        r.update(stage="vote",sheriff=3,queue=[0,1,3,4,5,6,7,8],alive=[0,1,3,4,5,6,7,8])
        for choice in [2,4,2,4,4,4,2,0]:
            self.assertFalse(cues(r))
            play(r,choice)
        votes,result=cues(reopen(r))[:2]
        self.assertEqual(sum(w for _,target,w in votes["votes"] if target==1),7)
        self.assertEqual(votes["votes"][-1],[8,-1,0])
        self.assertEqual(result["kind"],"exile")
        self.assertEqual(result["targets"],[3])

    def test_legacy_and_spoof(self):
        r=match()
        r.update(queue=[0],stage="day")
        engine.accept(r,dict(text="票型　1 → 2"))
        self.assertEqual([c["kind"] for c in cues(r)],["speech"])
        r.update(queue=[0],stage="vote")
        play(r,8)
        self.assertEqual(cues(r)[-1]["kind"],"reveal")
        self.assertIn(7,r["alive"])
        r["events"][-1]["cue"]["forbidden"]="secret"
        self.assertNotIn("forbidden",str(cues(r)))
        for e in r["events"]:
            e.pop("cue",None)
        self.assertFalse(cues(r))

    def test_all_pass(self):
        r=match(18)
        r.update(stage="revote",queue=list(range(16)),tied=[16,17])
        for _ in range(16):
            play(r,0)
        self.assertEqual([c["kind"] for c in cues(r)],["votes","no_exile"])

    def test_sealed_election(self):
        from test_boards import speeches
        r=match()
        for choice in (10,10,10,10,1,0):
            play(r,choice)
        self.assertFalse(cues(r))
        for i in range(12):
            play(r,int(i==9))
            self.assertNotIn("dawn",str(cues(r)))
        speeches(r)
        play(r,0)
        play(r,3)
        effects=cues(reopen(r))
        self.assertEqual([e["kind"] for e in effects if e["kind"]!="speech"],
                         ["signup","withdraw","elect","dawn","badge"])
        self.assertEqual(effects[-2]["targets"],[9])
        self.assertEqual(effects[-1]["source"],9)
        self.assertEqual(effects[-1]["targets"],[2])

    def test_shots_and_finish(self):
        import werewolf as w
        for target in (0,1):
            r=match(special=w.KING)
            r.update(alive=[0,6,8,9])
            w.resolve(r,[6],"天亮","day")
            play(r,target)
            if target:
                self.assertFalse(r["result"])
                r=reopen(r)
                play(r,9)
            self.assertEqual(cues(r)[-1]["kind"],"finish")
            self.assertEqual(cues(r)[1]["targets"],[0] if target else [])
            self.assertEqual(r["result"],"好人胜利" if target else "狼人胜利")
        r=match()
        w.resolve(r,r["alive"],"天亮","day",r["alive"])
        self.assertEqual([c["kind"] for c in cues(r)],["dawn","finish"])
        self.assertIn("平局",r["result"])

    def test_night_projection(self):
        from copy import deepcopy
        r=match(12)
        for choice in (10,10,10,10):
            play(r,choice)
        other=deepcopy(r)
        play(r,1)
        play(other,2)
        self.assertEqual(engine.public_room(r,"watch"),engine.public_room(other,"watch"))
        self.assertFalse(cues(r))
        self.assertEqual(cues(r,"god")[-1]["targets"],[0])
        self.assertEqual(cues(other,"god")[-1]["targets"],[1])
        play(r,1)
        play(other,11)
        self.assertEqual(cues(r,"god")[-1]["targets"],[9])
        self.assertEqual(cues(other,"god")[-1]["targets"],[9])
        self.assertEqual(cues(r,"god")[-1]["kind"],"save")
        self.assertEqual(cues(other,"god")[-1]["kind"],"poison")
        self.assertFalse(cues(r))
        self.assertFalse(cues(other))
        self.assertNotIn("targets",str(engine.visible(r,8)))

    def test_speech_stays_speech(self):
        r=match()
        r.update(stage="day",queue=[0,2])
        engine.accept(r,dict(text="我开枪，3 号出局"))
        self.assertEqual(cues(r)[-1]["kind"],"speech")
        self.assertEqual(engine.public_room(r,"watch")["speakers"],[2])
        self.assertIn(2,r["alive"])
