"""Before-dawn elections. The sealed night result stays in the match until closure."""
from collections import Counter

from journal import add, ballots

BALLOTS = {"elect", "reelect"}
SECRET = BALLOTS | {"signup", "withdraw"}
CAMPAIGN = SECRET | {"campaign","runoff"}
LABELS = dict(signup="警长报名", campaign="竞选发言", withdraw="退选确认",
              elect="警长投票", runoff="竞选平票发言", reelect="警长复投",
              direction="警长选发言方向", badge="移交警徽")


def begin(r, dead, message):
    r.update(sealed=dict(dead=dead,message=message),stage="signup",queue=r["alive"].copy(),
             pending={}, candidates=[],electors=[])


def options(r):
    stage=r["stage"]
    if stage=="signup":
        return {0:"不上警",1:"竞选警长"}
    if stage=="withdraw":
        return {0:"继续参选",1:"退选"}
    if stage in BALLOTS:
        return {**{n+1:f"选 {n+1} 号" for n in r["candidates"]},0:"弃票"}
    if stage=="badge":
        return {0:"撕毁警徽",**{i+1:f"移交 {i+1} 号" for i in r["alive"] if i!=r["exposed"]}}
    if stage=="direction":
        return {1:"按座号递增，警长最后",2:"按座号递减，警长最后"}
    return {}


def elect(r, winner=None):
    r["sheriff"]=winner
    add(r,-1,"本局无警长" if winner is None else f"{winner+1} 号当选警长",
        kind="elect",targets=[] if winner is None else [winner])
    return r.pop("sealed")


def list_seats(values):
    return "、".join(f"{i+1} 号" for i in values) or "无人"


def advance(r,i,choice,text):
    stage=r["stage"]
    if stage in ("campaign","runoff"):
        add(r,i,text,kind="speech",source=i)
    else:
        r["pending"][str(i)]=choice
    if r["queue"]:
        return
    votes,r["pending"]=r["pending"],{}
    if stage=="signup":
        r["candidates"]=[j for j in r["alive"] if votes[str(j)]]
        r["electors"]=[j for j in r["alive"] if not votes[str(j)]]
        add(r,-1,"上警 · "+list_seats(r["candidates"]),kind="signup",targets=r["candidates"][:])
        if not r["candidates"]:
            return elect(r)
        r.update(stage="campaign",queue=r["candidates"].copy())
    elif stage=="campaign":
        r.update(stage="withdraw",queue=r["candidates"].copy())
    elif stage=="withdraw":
        r["candidates"]=[j for j in r["candidates"] if not votes[str(j)]]
        add(r,-1,"留在警上 · "+list_seats(r["candidates"]),kind="withdraw",targets=r["candidates"][:])
        if len(r["candidates"])<=1:
            return elect(r,next(iter(r["candidates"]),None))
        if not r["electors"]:
            return elect(r)
        r.update(stage="elect",queue=r["electors"].copy())
    elif stage=="runoff":
        r.update(stage="reelect",queue=r["electors"].copy())
    else:
        add(r,-1,"警长票型　"+"　".join(f"{int(k)+1} → "+(str(v) if v else "弃票") for k,v in votes.items()),
            kind="votes",votes=ballots({k:v-1 for k,v in votes.items()}))
        counts=Counter(v-1 for v in votes.values() if v)
        tied=[j for j,c in counts.items() if c==max(counts.values())]
        if len(tied)==1:
            return elect(r,tied[0])
        if not tied or stage=="reelect":
            return elect(r)
        r.update(stage="runoff", candidates=tied, queue=tied.copy())


def order(r,choice):
    lead=r["sheriff"]
    n=len(r["seats"])
    sign=1 if choice==1 else -1
    lineup=sorted(r["alive"],key=lambda j:((j-lead)*sign)%n or n)
    add(r,-1,"发言顺序 · "+list_seats(lineup),kind="direction",order=lineup[:])
    r.update(stage="day",queue=lineup)
