"""Shared match events and safe phase labels."""
from datetime import datetime

import clash

STAGES = dict(signup="警长报名", campaign="竞选发言", withdraw="退选确认", elect="警长投票",
              runoff="竞选平票发言", reelect="警长复投", direction="警长选方向", badge="移交警徽",
              clash="三军争衡",chat="自由讨论", opening="独立立论", ask="交叉提问", answer="回应质询",
              closing="双方结辩", judge="裁判评分", night="夜间行动", day="白天讨论",
              vote="秘密投票", polar="平票发言", revote="再次投票", summary="讨论总结",
              shot="出局开枪", farewell="遗言", finished="已结束")


def check(ok, message="操作无效"):
    if not ok:
        raise ValueError(message)


def phase(r):
    prefix = ""
    if r["stage"] != "finished":
        if r["mode"] == "wolf":
            prefix = f"第 {r['turn']} 天 · "
        if r["stage"] == "clash":
            prefix = f"第 {r['turn']} / {clash.ROUNDS} 轮 · "
        if r["stage"] == "chat":
            prefix = f"第 {r['turn']} / {r['rounds']} 轮 · "
    return prefix + STAGES[r["stage"]]


# Only committed rule events can create cues. Seat references are zero-based.
CUES = {
    "identity": (),
    "guard": ("source","targets"), "inspect": ("source","targets"),
    "propose": ("source","targets"), "choose": ("source","targets"),
    "save": ("source","targets"), "poison": ("source","targets"),
    "skip": ("source",), "speech": ("source",),
    "signup": ("targets",), "withdraw": ("targets",), "elect": ("targets",),
    "badge": ("source","targets"), "direction": ("order",), "dawn": ("targets",),
    "shot": ("source","targets"), "blast": ("source","targets"), "finish": ("reason",),
    "votes": ("votes",), "tie": ("targets",), "exile": ("targets",),
    "reveal": ("targets",), "no_exile": (),
}


def cue(event):
    value=event.get("cue",{})
    kind=value.get("kind")
    if kind in CUES:
        return {k:value[k] for k in ("kind","day","stage",*CUES[kind]) if k in value}


def ballots(votes, sheriff=None):
    return [[int(i),j,0 if j<0 else 3 if int(i)==sheriff else 2] for i,j in votes.items()]


def add(r, seat, text, audience=None, *, kind=None, **facts):
    event = dict(seat=seat, text=text, time=datetime.now().strftime("%H:%M"), phase=phase(r),
                 step=r["step"], audience=audience, alive=list(r["alive"]))
    if seat >= 0 and r.get("club"):
        event["credit"] = r["seats"][seat]["model"]
    if kind:
        event["cue"]=dict(kind=kind,day=r["turn"],stage=r["stage"],**facts)
    r["events"].append(event)


def finish(r, message, reason=None):
    add(r, -1, message, kind="finish" if reason else None, reason=reason)
    r.pop("seat_notes",None)
    r.pop("deferred",None)
    r.update(stage="finished", queue=[], result=message, pending={}, error="")
