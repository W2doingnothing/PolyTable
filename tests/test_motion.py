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
        self.assertFalse(cues(r))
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
