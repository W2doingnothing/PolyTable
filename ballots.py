"""Optional parallel, independent secret votes, with durable out-of-order arrivals."""
import asyncio
from copy import deepcopy
import sqlite3
import time

import billing
import clubs
import engine
import ledger
import providers
import sheriff

STAGES=sheriff.BALLOTS|{"vote","revote"}


def eligible(r):
    return r.get("club") and r["stage"] in STAGES and not r["attempts"] and len(r["queue"])>1


def persist(app,r,positions):
    with app.db:
        for pos in positions:
            ledger.save(app.db,r,pos,r["records"][pos-1])
        clubs.store(app.db,r["id"],r)
    app.signal()


def recover(app,r):
    positions=[]
    for pos,row in enumerate(r["records"],1):
        if row["status"]=="未完成":
            row["status"]="中断"
            positions.append(pos)
    if positions:
        r.update(unknown=True,error="上次调用中断，进度已保留，请核对消耗后重试")
        persist(app,r,positions)


def consume(app,r):
    key=str(r["queue"][0])
    action=r.get("deferred",{}).get(key)
    if not action:
        return False
    app.commit_turn(r,action)
    return True


async def solicit(app,r,job):
    pos,i,model,messages,output,shadow=job
    record=r["records"][pos-1]
    diag={}
    started=time.monotonic()
    try:
        text,usage=await asyncio.wait_for(providers.request(model,messages,output,diagnostic=diag),
                                          model.get("timeout",providers.DEFAULT_TIMEOUT))
        billing.settle(r,record,usage)
        action=providers.decode(shadow,text)
        engine.validate(shadow,action)
        if asyncio.current_task().cancelling():
            raise asyncio.CancelledError
        # Never save free-form ballot reasons, raw response or hidden reasoning.
        value={"target":action["target"]}
        if action.get("memo"):
            value["memo"]=action["memo"]
        r.setdefault("deferred",{})[str(i)]=value
        record.update(status="完成")
    except asyncio.CancelledError:
        record.update(status="已取消")
        raise
    except Exception as exc:
        record.update(status="失败")
        record["reason"]=("请求超时" if isinstance(exc,TimeoutError) else
                           "目标或格式无效" if isinstance(exc,ValueError) else "请求异常")
    finally:
        if "reported" in diag:
            billing.settle(r,record,diag.pop("reported"))
        if "usage" not in record:
            r["unknown"]=True
        record.update(diag,ms=round((time.monotonic()-started)*1000))
        persist(app,r,[pos])


async def wave(app,r):
    width=ledger.settings(app.db,r["club"]).ballots
    if width<2:
        return False
    jobs=[]
    pending=app.inflight.copy()
    candidate=deepcopy(r)
    held=0
    with app.db:
        for offset,i in enumerate(r["queue"][:width]):
            if str(i) in r.get("deferred",{}) or candidate["calls"]>=r["limit"]:
                break
            model=app.model_for(r,i)
            if not model or model.get("retries") or model.get("backups") or not ledger.capacity(app.db,model,pending):
                break
            shadow={**r,"queue":[i],"pending":{}}
            messages=app.messages(shadow,i)
            output=min(r["output"],model.get("output_limit",r["output"]))
            record=dict(seat=i,model=model["label"],step=r["step"]+offset,status="未完成",
                        stage=r["stage"],account=model.get("account") or "未命名",purpose="对局")
            blocked=billing.prepare({**r,"output":output,"cost":r["cost"]+held},record,model,messages)
            if blocked or (model.get("context_limit") and record["prompt_bytes"]+output>model["context_limit"]):
                break
            if ledger.preflight(app.db,r,record):
                break
            candidate["records"].append(record)
            candidate["calls"]+=1
            held+=record.get("reserve",0)
            pos=len(candidate["records"])
            ledger.save(app.db,candidate,pos,record)
            jobs.append((pos,i,model,messages,output,shadow))
            pending[(r["id"],i)]=model
        if not jobs:
            return False
        candidate["error"]=""
        clubs.store(app.db,r["id"],candidate)
    r.update(candidate)
    app.inflight.update(pending)
    app.signal()
    try:
        results=await asyncio.gather(*(solicit(app,r,j) for j in jobs),return_exceptions=True)
        if any(isinstance(item,BaseException) for item in results):
            raise sqlite3.OperationalError("ballot checkpoint")
        for pos,i,*_ in jobs:
            row=r["records"][pos-1]
            if row["status"]!="完成":
                r["attempts"]+=1
                r["error"]=f'密投{row["reason"]} · {row.get("finish","none")} · 正文 {row.get("chars",0)} 字，已暂停。重试仅补缺票。'
                app.persist(r)
                break
            consume(app,r)
    except asyncio.CancelledError:
        recover(app,r)
        r["error"]="密投已暂停，已收票保留，未完成席位可重试"
        app.persist(r)
        raise
    finally:
        for _,i,*_ in jobs:
            app.inflight.pop((r["id"],i),None)
        app.capacity_changed.set()
    return True
