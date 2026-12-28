"""Per-seat wolf lessons, with peer identities resolved from the finished table only."""
import secrets

from pydantic import Field, StrictInt

import growth
from engine import Spec, check

OUTPUT=1600
MAX_PEERS=4


class Impression(Spec):
    seat: StrictInt
    note: str=Field(min_length=1,max_length=200)
    tag: str=Field("",max_length=30)
    trust: StrictInt | None=Field(None,ge=-5,le=5)
    affinity: StrictInt | None=Field(None,ge=-5,le=5)
    threat: StrictInt | None=Field(None,ge=-5,le=5)
    synergy: StrictInt | None=Field(None,ge=-5,le=5)
    refs: list[StrictInt]=Field(min_length=1,max_length=6)


class Lesson(Spec):
    note: str=Field(min_length=1,max_length=400)
    refs: list[StrictInt]=Field(min_length=1,max_length=6)
    strategy: str=Field("",max_length=160)
    impressions: list[Impression]=Field(default_factory=list,max_length=MAX_PEERS)


def roster(g,r):
    rows=[]
    for i,s in enumerate(r["seats"],1):
        cid=s["character"]
        model=growth.member(g,cid)["model"]
        b=g.get("journals",{}).get(cid,{})
        notes=[n for n in b.get("notes",[]) if n["source"]==r["id"]]
        rows.append(dict(seat=i,name=s["name"],model=model,notes=notes,
                         done=r["id"] in b.get("processed",[]),
                         ai=s["model"]!="human" and model!="human"))
    return rows


def withdraw(g,r,i):
    cid=r["seats"][i-1]["character"]
    b=growth.book(g,cid)
    source=r["id"]
    check(source in b["processed"],"本席尚未复盘")
    check(not any(n["locked"] for n in b["notes"] if n["source"]==source)
          and not any(c["field"] in b["locks"] for c in b["changes"] if c["source"]==source),
          "含锁定记忆或成长字段，请先解锁")
    growth.revoke_book(b,source)
    growth.audit(g,cid,"撤回独立复盘",source)


def request(g,r,i,opt,facts):
    cid=r["seats"][i-1]["character"]
    me=growth.member(g,cid)
    data=dict(facts,me=i,persona=me.get("persona",""),
              profile=growth.profile(growth.book(g,cid)))
    if r.get("winners"):
        data["won"]=i-1 in r["winners"]
    if len(facts["events"])>1 and opt.roles:
        data["my_role"]=r["roles"][i-1]
    task=("你是 me 号。独立回看当时能知道什么、哪次识破或误判、下次如何验证。区分事后才揭晓的信息。"
          "只写可迁移的策略，不沿用身份、座号或转述私密原文。仅战果时不推断行为。仅输出中文 JSON "
          '{"note":"个人经验400字内","refs":[1],"strategy":"可选策略160字内"}。'
          "refs 引用1到6个材料事件ref。")
    if opt.relations and len(facts["events"])>1:
        task+=('可在同一对象另附 "impressions":[{"seat":2,"note":"主观印象200字内",'
               '"tag":"标签30字内","trust":1,"refs":[2]}]。仅评有行为依据的其他席，最多四人，'
               '不把阵营当性格。可选 trust、affinity、threat、synergy 为 -5 至 5 整数。')
    return task,data


def save(g,r,i,lesson,label,relations):
    cid=r["seats"][i-1]["character"]
    peers=set()
    for item in lesson["impressions"]:
        peer=item["seat"]
        check(relations and 1<=peer<=len(r["seats"]) and peer!=i and peer not in peers,
              "评价对象无效或不允许写入，未保存该席")
        peers.add(peer)
    value=growth.Reflection(note=lesson["note"],strategy=lesson["strategy"]).model_dump()
    growth.record(g,r,cid,value,category="经验",refs=lesson["refs"],author=label)
    for item in lesson["impressions"]:
        peer=r["seats"][item["seat"]-1]["character"]
        meta={k:v for k,v in item.items() if k!="seat"}
        growth.book(g,cid)["notes"].append(dict(meta,id=secrets.token_hex(8),source=r["id"],peer=peer,
            category="主观印象",locked=False,game="wolf",importance=3,author=label))
