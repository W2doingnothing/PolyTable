"""Host-only accounting. The check and durable reservation never yield to another worker."""
from datetime import datetime
from decimal import Decimal
import json
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field
from journal import check


class Limits(BaseModel):
    model_config=ConfigDict(extra="forbid",allow_inf_nan=False,strict=True)
    money: float=Field(0,ge=0,le=1000000)
    calls: int=Field(0,ge=0,le=1000000)
    reviews: int=Field(1,ge=1,le=18)
    ballots: int=Field(1,ge=1,le=18)
    parallel: int=Field(4,ge=1,le=32)


def settings(db,key=""):
    row=db.execute("SELECT value FROM preferences WHERE id=?",("limits:"+key,)).fetchone()
    return Limits.model_validate_json(row[0]) if row else Limits()


def configure(db,club,command):
    global_limit=Limits.model_validate(command["global"])
    local=Limits.model_validate(command["local"])
    with db:
        db.executemany("INSERT OR REPLACE INTO preferences VALUES(?,?)",
                       [("limits:",global_limit.model_dump_json()),("limits:"+club,local.model_dump_json())])


def date():
    return datetime.now().astimezone().date().isoformat()


def init(db,rooms):
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS charges(
            match TEXT, seq INTEGER, club TEXT, day TEXT, detail TEXT,
            PRIMARY KEY(match,seq))""")
        db.execute("CREATE INDEX IF NOT EXISTS charges_by_day ON charges(day)")
        for rowid,raw in db.execute("SELECT rowid,detail FROM charges WHERE match LIKE 'aux-%'").fetchall():
            d=json.loads(raw)
            if d["status"]=="未完成":
                d["status"]="中断"
                db.execute("UPDATE charges SET detail=? WHERE rowid=?",(json.dumps(d),rowid))
        if not db.execute("SELECT 1 FROM preferences WHERE id='metered'").fetchone():
            for r in rooms.values():
                for pos,entry in enumerate(r["records"],1):
                    if entry.get("requested_at"):
                        save(db,r,pos,entry)
            db.execute("INSERT INTO preferences VALUES('metered','1')")


def save(db,r,pos,entry):
    if not entry.get("requested_at"):
        return
    day=entry.get("day") or datetime.fromisoformat(entry["requested_at"]).astimezone().date().isoformat()
    detail={k:entry[k] for k in ("model_id","model","provider","account","requested_at","price",
              "usage","cost","usd","reserve","status","purpose") if k in entry}
    if entry.get("seat",-1)>=0:
        seat=r["seats"][entry["seat"]]
        detail.update(character=seat["character"],name=seat["name"])
    detail["game"]=r["mode"]
    db.execute("INSERT OR REPLACE INTO charges VALUES(?,?,?,?,?)",
               (r["id"],pos,r.get("club",""),day,json.dumps(detail,ensure_ascii=False)))


def review_total(db,match):
    total=decimal(0)
    for raw, in db.execute("SELECT detail FROM charges WHERE match GLOB ?",("aux-"+match+"-*",)):
        item=json.loads(raw)
        value=item.get("cost",item.get("reserve") if item["status"]=="未完成" else None)
        if value is None:
            return None
        total+=decimal(value)
    return float(total)


def detach(db,match):
    # Keep only accounting amounts and the budget bucket. Drop names and match identifiers.
    for rowid,raw in db.execute("SELECT rowid,detail FROM charges WHERE match=? OR match GLOB ?",(match,"aux-"+match+"-*")).fetchall():
        d=json.loads(raw)
        summary={k:d[k] for k in ("cost","usd","reserve","status") if k in d}
        db.execute("UPDATE charges SET match=NULL,detail=? WHERE rowid=?",(json.dumps(summary),rowid))


def forget_club(db,key):
    for mid, in db.execute("SELECT DISTINCT match FROM charges WHERE club=? AND match IS NOT NULL",(key,)).fetchall():
        detach(db,mid)
    db.execute("UPDATE charges SET club=NULL WHERE club=?",(key,))
    db.execute("DELETE FROM preferences WHERE id=?",("limits:"+key,))


def decimal(value):
    return Decimal(str(value))


def preflight(db,room,item):
    item["day"]=date()
    for scope,club in (("全局每日",""),("本房累计",room.get("club"))):
        if club is None:
            continue
        limits=settings(db,club)
        if not limits.calls and not limits.money:
            continue
        query,args=("club=?",club) if club else ("day=?",item["day"])
        lines=db.execute("SELECT detail FROM charges WHERE "+query,(args,)).fetchall()
        if limits.calls and len(lines)>=limits.calls:
            return scope+"调用次数达到上限"
        if limits.money:
            if "reserve" not in item:
                return scope+"无法估价，请检查单价和汇率"
            total=decimal(item["reserve"])
            for raw, in lines:
                d=json.loads(raw)
                if "cost" in d:
                    total+=decimal(d["cost"])
                elif d["status"]=="未完成" and "reserve" in d:
                    total+=decimal(d["reserve"])
                else:
                    return scope+"存在未知费用，已暂停"
            if total>decimal(limits.money):
                return scope+"预算不足，含在途预留"
    return ""


def route(model):
    return (urlsplit(model["url"]).netloc,model.get("ref") or model.get("account") or "default",
            model["model"])


def capacity(db,model,pending):
    if len(pending)>=settings(db).parallel:
        return False
    key=route(model)
    for n,field in enumerate(("provider_limit","account_limit","model_limit"),1):
        other=[m for m in pending.values() if route(m)[:n]==key[:n]]
        if len(other)>=min(m.get(field,4) for m in [model,*other]):
            return False
    return True


def report(db,clubs,club,period,group):
    check(period in ("day","month","all") and group in ("provider","account","model_id","club",
          "character","game","purpose","status"),"无效统计条件")
    prefix={"day":date(),"month":date()[:7],"all":""}[period]
    rows={}
    recent=[]
    matches=set()
    match_cost=Decimal(0)
    valid=True
    for mid,c,raw in db.execute("SELECT match,club,detail FROM charges WHERE day LIKE ? ORDER BY rowid DESC",
                                (prefix+"%",)):
        d=json.loads(raw)
        label=d.get(group) or "未记录"
        if group=="club":
            label=clubs.get(c,{}).get("name","已移除或旧局")
        if group=="character" and d.get("character"):
            label=d["name"]+" · "+d["character"][:8]
        if mid and not mid.startswith("aux-"):
            matches.add(mid)
            match_cost+=decimal(d.get("cost",0))
            valid=valid and "cost" in d
        elif not mid:
            label="已移除"
        if len(recent)<50 and mid:
            recent.append(d)
        for key in (None,label):
            row=rows.setdefault(key,dict(label=key,calls=0,unknown=0,failed=0,held=0,cny=0,usd=0,
                                         missing_usd=0))
            row["calls"]+=1
            row["failed"]+=d["status"] in ("失败","中断","已取消")
            row["cny"]+=d.get("cost",0)
            row["usd"]+=d.get("usd",0)
            row["missing_usd"]+="usd" not in d
            row["unknown"]+="cost" not in d
            row["held"]+=d.get("reserve",0)
    average=float(match_cost/len(matches)) if matches and valid else None
    return {"average":average,"rows":list(rows.values()),"recent":recent,"matches":len(matches),
            "global":settings(db).model_dump(),"local":settings(db,club).model_dump()}
