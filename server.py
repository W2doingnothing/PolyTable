import asyncio
from copy import deepcopy
import json
import secrets
import socket
import sqlite3
import time
import ipaddress
import ssl
from pathlib import Path
from contextlib import suppress
from datetime import datetime, timedelta, timezone
from fastapi import FastAPI, Request, WebSocket, HTTPException
from fastapi.responses import FileResponse
from pydantic import ValidationError
import httpx
import uvicorn
import engine as game
from engine import check
import providers
import characters
import clubs
import portraits
import billing
import ledger
import sharing
import growth
import activities
import ballots
import werewolf
from version import VERSION

ROOT = Path(__file__).resolve().parent / "web"
MAX_BODY = 65536
MODEL_TIMEOUT = providers.DEFAULT_TIMEOUT
ORDER_DELAY = 1.1


def addresses():
    items = socket.getaddrinfo(socket.gethostname(),None,socket.AF_INET)
    return sorted({a[4][0] for a in items if ipaddress.ip_address(a[4][0]).is_private
                   and not ipaddress.ip_address(a[4][0]).is_loopback})


def certificate(folder, ip):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization as fmt
    from cryptography.hazmat.primitives.asymmetric import ec
    keyfile, crt = folder/"server.key",folder/"server.crt"
    now=datetime.now(timezone.utc)
    key=ec.generate_private_key(ec.SECP256R1())
    name=x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME,"PolyTable LAN")])
    cert=(x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
          .serial_number(x509.random_serial_number()).not_valid_before(now-timedelta(minutes=5))
          .not_valid_after(now+timedelta(days=7))
          .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(ip))]),critical=False)
          .sign(key,hashes.SHA256()))
    keyfile.write_bytes(key.private_bytes(fmt.Encoding.PEM,fmt.PrivateFormat.PKCS8,fmt.NoEncryption()))
    crt.write_bytes(cert.public_bytes(fmt.Encoding.PEM))
    return dict(ssl_keyfile=str(keyfile),ssl_certfile=str(crt)),cert.fingerprint(hashes.SHA256()).hex(":")


def listener(ip):
    s=socket.socket()
    s.bind((ip,0))
    s.setblocking(False)
    s.listen(64)
    return s


def runner(app, **kwargs):
    return uvicorn.Server(uvicorn.Config(app,log_config=None,access_log=False,log_level="error",
        proxy_headers=False,ws="websockets-sansio",ws_max_size=4096,lifespan="off",timeout_keep_alive=1,timeout_graceful_shutdown=3,**kwargs))


class Talk:
    def __init__(self,folder,restart=None,shortcut=None):
        self.restart=restart
        self.shortcut=shortcut
        self.folder=Path(folder)
        self.folder.mkdir(exist_ok=True,parents=True)
        self.db=clubs.open_store(self.folder)
        self.directory=clubs.Directory(self.db,self.folder)
        data={k:json.loads(v) for k,v in self.db.execute("SELECT id,body FROM data ORDER BY rowid")}
        self.models=data.pop("models",{})
        self.presets=data.pop("presets",[])
        self.rooms=data
        characters.upgrade(self.presets,self.rooms)
        self.deletion=None
        self.owner=secrets.token_urlsafe(32)
        self.share={}
        self.codes={}
        self.invites=sharing.Invitations()
        self.lan=None
        self.workers={}
        self.plans={}
        self.finish_after=set()
        self.inflight={}
        self.capacity_changed=asyncio.Event()
        self.active=None
        self.worker=None
        ledger.init(self.db,self.rooms)
        self.revision=0
        self.lock=asyncio.Lock()
        self.clients=set()
        self.revoked=0
        for r in self.rooms.values():
            ballots.recover(self,r)

    def running(self):
        return set(self.workers) | ({self.active} if self.active else set())

    def stopped(self,key):
        self.workers.pop(key,None)
        self.active=next(iter(self.workers),None)
        self.worker=self.workers.get(self.active)
        self.signal()

    def save(self,key,value):
        with self.db:
            clubs.store(self.db,key,value)
        self.signal()

    def signal(self):
        self.revision+=1
        for event in self.clients:
            event.set()

    def persist(self,r):
        self.save(r["id"],r)

    def access(self,token,lan):
        if lan:
            return self.codes.get(token) or self.invites.access(token)
        return "host" if token and token.isascii() and secrets.compare_digest(self.owner,token) else None

    def snapshot(self,access,key,view,club_id=""):
        host=access=="host"
        if host:
            group=self.directory.select(club_id)
            rooms=[r for r in reversed(self.rooms.values()) if r.get("club",group["id"])==group["id"]
                   and ("club" in r or group["id"]==self.directory.select("")["id"])]
            room=next((r for r in rooms if r["id"]==key),None)
        else:
            room=self.rooms[self.share["room"]]
            rooms=[room]
        if not room and rooms:
            room=rooms[0]
        info=game.public_room(room,access,view) if room else None
        result={"version":VERSION,"logo":self.directory.logo,"access":access,"rev":self.revision,"room":info,
                "rooms":[dict(id=o["id"],title=o["title"],mode=o["mode"],done=not o["queue"]) for o in rooms],
                "running":bool(room and room["id"] in self.running())}
        if host:
            share=self.share.copy()
            if share.get("room") in self.rooms and self.rooms[share["room"]].get("club"):
                share["grants"]=self.invites.display(self.rooms[share["room"]])
            result.update(share=share,providers=providers.PRESETS,models=[{k:v for k,v in m.items() if k!="ref"} |
                          {"saved":bool(m.get("ref"))} for m in self.models.values()],
                          portraits=portraits.catalog(self.db,group["id"]),portrait_side=portraits.SIDE,
                          portrait_limit=portraits.MAX_PORTRAITS,portrait_name=portraits.MAX_NAME,
                          standings=characters.standings(rooms,group["id"]),
                          planning=sorted(self.plans),running_ids=sorted(self.running()),running_club=self.rooms.get(self.active,{}).get("club"),
                          club={k:v for k,v in group.items() if k not in ("journals","journal_log","plan","past_plans","lobby","gm_log")},clubs=[dict(id=g["id"],name=g["name"]) for g in self.directory.items.values()],
                          can_shuffle=True,can_fx=True,can_import=self.directory.can_import(),logos=clubs.LOGOS,can_sync_logo=self.shortcut is not None,
                          gods=werewolf.GODS, boards=[werewolf.recommendation(n) for n in range(werewolf.QUICK,werewolf.MAX_SEATS+1)],
                          presets=group["members"],active=self.active,can_restart=self.restart is not None)
        if not host and room and room.get("club"):
            # A public client's revision must not count hidden actions or other rooms.
            if room["stage"] in werewolf.PRIVATE and not info["god"]:
                result["running"]=False
            result["rev"]=str(hash(json.dumps({**result,"rev":0},sort_keys=True)))
        return result

    def portrait_images(self,access,club):
        if access=="host":
            return portraits.images(self.db,self.directory.select(club)["id"])
        check((access in ("watch","player",*sharing.MANAGERS) or sharing.player(access)) and self.share.get("room"),"没有操作权限")
        r=self.rooms[self.share["room"]]
        return portraits.images(self.db,r.get("club"),[s["avatar"] for s in r["seats"]])

    def model_for(self,r,i):
        name=r["seats"][i]["model"]
        if name in ("demo","human"):
            return None
        check(name in self.models, "请重新配置模型 "+name)
        model=self.models[name]
        check(not r["local"] or providers.local(model["url"]),"本地模式禁止远程模型")
        return model

    def displays(self,r):
        if "disclosure" in r:
            r["display"]={str(i):self.models[s["model"]]["model"] for i,s in enumerate(r["seats"])
                          if s["model"] in self.models}

    def configure(self,r):
        self.displays(r)
        for i in range(len(r["seats"])):
            m=self.model_for(r,i)
            if m and r["budget"]:
                check(m["input_price"] is not None and m["output_price"] is not None,
                      "设置费用上限前，请先填写每个模型的单价")
                check(m.get("currency")!="USD" or m.get("cny_per_usd"), "美元计价请先填写人民币汇率")

    async def start_share(self,key,ip):
        check(not self.lan,"请先关闭之前的共享")
        check(ip in addresses() or ip=="127.0.0.1","请选择本机局域网地址")
        opts,fingerprint=certificate(self.folder,ip)
        sock=listener(ip)
        port=sock.getsockname()[1]
        url=f"https://{ip}:{port}"
        web=runner(make_app(self,True,url),**opts)
        task=asyncio.create_task(web.serve(sockets=[sock]))
        try:
            for _ in range(100):
                if web.started:
                    break
                if task.done():
                    break
                await asyncio.sleep(.025)
            check(web.started,"共享服务启动失败")
        except BaseException:
            web.should_exit=True
            sock.close()
            raise
        finally:
            (self.folder/"server.key").unlink(missing_ok=True)
        self.lan=(web,task)
        watch,player=secrets.token_urlsafe(12),secrets.token_urlsafe(12)
        self.share=dict(room=key,url=url,watch=watch,player=player,fingerprint=fingerprint)
        self.codes={watch:"watch"}
        self.invites=sharing.Invitations()
        r=self.rooms[key]
        if r.get("club"):
            del self.share["player"]
            for role in sharing.grants(r):
                if sharing.player(role):
                    self.invites.issue(r,role)
        else:
            self.codes[player]="player"
        self.signal()

    async def stop_share(self):
        if self.lan:
            web,task=self.lan
            self.share={}
            self.codes={}
            self.invites=sharing.Invitations()
            self.revoked+=1
            self.signal()
            for listening in web.servers:
                listening.close()
            for conn in list(web.server_state.connections):
                conn.transport.abort()
            web.should_exit=True
            await task
            self.lan=None

    async def stop_programs(self):
        tasks=list(self.plans.values())
        for job in tasks:
            job.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)
        self.plans.clear()

    async def shutdown(self):
        self.owner=""
        self.signal()
        await self.stop_share()
        await self.stop_programs()
        tasks=list(self.workers.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)
        self.workers.clear()
        self.active=self.worker=None
        self.db.close()

    def commit_turn(self,r,action,override=None):
        # Only publish the candidate once the entire turn is durable.
        candidate=deepcopy(r)
        seat=candidate["queue"][0]
        candidate.get("deferred",{}).pop(str(seat),None)
        if override:
            candidate.setdefault("interventions",[]).append(dict(step=r["step"],by=override,action="act"))
        if "ticket" in candidate:
            candidate["ticket"]=secrets.randbits(48)
        game.accept(candidate,action)
        if candidate["records"]:
            latest=candidate["records"][-1]
            if latest["step"]==r["step"] and latest["status"]=="完成":
                for event in candidate["events"][len(r["events"]):]:
                    if event.get("seat")==seat and "credit" in event:
                        event["credit"]=latest["model"]
                        if latest.get("model_id"):
                            event["executed"]=latest["model_id"]
        previous=candidate.get("once",{}).pop(str(seat),None)
        if previous is not None:
            candidate["seats"][seat]["model"]=previous
        self.displays(candidate)
        self.persist(candidate)
        r.clear()
        r.update(candidate)

    def messages(self,r,i):
        memories=characters.summarize(self.rooms,r,i)
        if r.get("club"):
            memories.extend(growth.recall(self.directory.items[r["club"]],r,i))
        return game.prompt(r,memories)

    async def run(self,r,auto):
        retry=0
        try:
            while r["queue"]:
                i=r["queue"][0]
                if i in sharing.humans(r):
                    break
                if ballots.consume(self,r):
                    if not auto:
                        break
                    continue
                primary=self.model_for(r,i)
                model=primary
                if primary:
                    switch=retry-primary.get("retries",0)-1
                    if switch>=0:
                        model=self.models.get(primary["backups"][switch])
                        if not model or r["local"] and not providers.local(model["url"]):
                            r["error"]="备用模型已不可用或越过本机限制，已暂停"
                            self.persist(r)
                            break
                    while not ledger.capacity(self.db,model,self.inflight):
                        self.capacity_changed.clear()
                        await self.capacity_changed.wait()
                if r["calls"]>=r["limit"] or r["budget"] and (r["unknown"] or r["cost"]>=r["budget"]):
                    r["error"]="达到调用或费用上限，或用量未知。请调整限额后继续。"
                    self.persist(r)
                    break
                if auto and ballots.eligible(r) and await ballots.wave(self,r):
                    if r["error"]:
                        break
                    continue
                req=self.messages(r,i)
                if r["attempts"]:
                    req[-1]["content"]+="\n前一次行动无效。严格按格式重新提交。"
                record=dict(seat=i,model=r["seats"][i]["model"],step=r["step"],status="未完成")
                record["stage"]=r["stage"]
                output=min(r["output"],model.get("output_limit",r["output"])) if model else r["output"]
                blocked=billing.prepare({**r,"output":output},record,model,req)
                if model:
                    record.update(account=model.get("account") or "未命名",model=model["label"],purpose="对局")
                    if model.get("context_limit") and record["prompt_bytes"]+output>model["context_limit"]:
                        blocked="输入字节估算与输出上限超出模型上下文，已暂停"
                    blocked=blocked or ledger.preflight(self.db,r,record)
                if blocked:
                    r["error"]=blocked
                    self.persist(r)
                    break
                r["records"].append(record)
                r["calls"]+=1
                r["error"]=""
                started=time.monotonic()
                try:
                    self.persist(r)
                except sqlite3.Error:
                    r["records"].pop()
                    r["calls"]-=1
                    r["error"]="无法写入调用检查点，本次未请求模型"
                    break
                diag={}
                try:
                    if model:
                        self.inflight[r["id"]]=model
                        timeout=model.get("timeout",MODEL_TIMEOUT)
                        if timeout==providers.DEFAULT_TIMEOUT:
                            timeout=MODEL_TIMEOUT
                        try:
                            text,usage=await asyncio.wait_for(providers.request(model,req,output,diagnostic=diag),timeout)
                        finally:
                            self.inflight.pop(r["id"],None)
                            self.capacity_changed.set()
                        diag.pop("reported",None)
                        billing.settle(r,record,usage)
                        action=providers.decode(r,text)
                    else:
                        await asyncio.sleep(.15)
                        action=providers.rehearsal(r)
                    if asyncio.current_task().cancelling():
                        raise asyncio.CancelledError
                    record.update(diag,status="完成")
                    record["ms"]=round((time.monotonic()-started)*1000)
                    self.commit_turn(r,action)
                    retry=0
                except asyncio.CancelledError:
                    record["status"]="已取消"
                    r["error"]="已取消，当前行动未提交，可重试"
                    if model and "reported" in diag:
                        billing.settle(r,record,diag.pop("reported"))
                    if model and "usage" not in record:
                        r["unknown"]=True
                    raise
                except Exception as exc:
                    record["status"]="失败"
                    r["attempts"]+=1
                    if "reported" in diag:
                        billing.settle(r,record,diag.pop("reported"))
                    if model and "usage" not in record:
                        r["unknown"]=True
                    if type(exc) is ValueError:
                        msg=str(exc)
                    elif isinstance(exc,(httpx.TimeoutException, TimeoutError)):
                        waiting=("等待响应头" if "http" not in diag else
                                 "等待首段正文" if "content_ms" not in diag else "等待完整响应")
                        msg=f"模型请求超时 · {waiting} · {round(time.monotonic()-started,1)} 秒"
                    elif isinstance(exc,httpx.TransportError):
                        msg="模型网络连接中断"
                    elif isinstance(exc,sqlite3.Error):
                        msg="存档写入失败，请检查磁盘空间"
                    else:
                        msg="模型请求或响应格式异常，请检查连接及协议"
                    if (model and not isinstance(exc,sqlite3.Error) and not r["unknown"]
                            and retry<primary.get("retries",0)+len(primary.get("backups",[]))):
                        retry+=1
                        continue
                    if model or r["attempts"]>=2:
                        r["error"]=("待裁决 · " if r["stage"]=="judge" else "")+msg+"。已暂停，可重试本次行动"
                        if model:
                            r["error"]+=f"（{'流式' if model['stream'] else '非流式'} · {diag.get('finish','none')} · 正文 {diag.get('chars',0)} 字）"
                        break
                    await asyncio.sleep(.35)
                    continue
                finally:
                    if record["status"]!="完成":
                        diag.pop("reported",None)
                        record.update(diag,ms=round((time.monotonic()-started)*1000))
                        try:
                            self.persist(r)
                        except sqlite3.Error:
                            r["error"]="无法写入存档，已暂停，请检查磁盘后重试"
                if not auto or r["order"]=="manual" and r["mode"]=="chat" or not r["queue"]:
                    break
                if r["queue"][0] in sharing.humans(r):
                    break
                await asyncio.sleep(ORDER_DELAY)
        except sqlite3.Error:
            r["error"]="密投检查点写入失败，已停止派发，请检查磁盘后重试"
        finally:
            self.stopped(r["id"])

    def release_key(self,ref):
        if (ref and all(m.get("ref")!=ref for m in self.models.values())
                and not self.db.execute("SELECT 1 FROM imported WHERE ref=?", (ref,)).fetchone()):
            providers.credential(ref,"")

    async def auxiliary(self,key,model,messages,purpose,secret=None,maximum=512):
        # Like a turn, reserve synchronously and keep failed calls on the ledger.
        key=self.directory.select(key)["id"]
        check(ledger.capacity(self.db,model,self.inflight),"已达并发上限，请稍后再试")
        record=dict(model=model["label"],account=model.get("account") or "未命名",
                    purpose=purpose,status="未完成")
        cap=min(maximum,model.get("output_limit",maximum))
        job=dict(id="aux-"+secrets.token_hex(12),club=key,mode="房务",budget=0,
                 tokens=0,cost=0,output=cap)
        blocked=billing.prepare(job,record,model,messages) or ledger.preflight(self.db,job,record)
        check(not blocked,blocked)
        check(not model.get("context_limit") or record["prompt_bytes"]+cap<=model["context_limit"],
              "预计超过模型上下文")
        with self.db:
            ledger.save(self.db,job,1,record)
        self.inflight[job["id"]]=model
        diag={}
        try:
            reply,usage=await asyncio.wait_for(providers.request(model,messages,cap,secret,diagnostic=diag),
                                               min(45,model.get("timeout",45)))
            billing.settle(job,record,usage)
            record["status"]="完成"
            return reply
        finally:
            self.inflight.pop(job["id"],None)
            self.capacity_changed.set()
            if record["status"]=="未完成":
                record["status"]="失败"
                if "reported" in diag:
                    billing.settle(job,record,diag["reported"])
            with self.db:
                ledger.save(self.db,job,1,record)

    async def settings(self,a,d):
        if a=="preset":
            seat=game.Seat.model_validate(d["seat"]).model_dump()
            portraits.verify(self.db,None,seat["avatar"])
            characters.assign([seat])
            check(seat["model"] in ("demo","human") or seat["model"] in self.models,"请重新选择模型")
            updated=[s for s in self.presets if s["character"]!=seat["character"]]
            check(all(s["name"]!=seat["name"] for s in updated),"名号重复，请编辑已有角色或更换名号")
            updated.append(seat)
            self.save("presets",updated)
            self.presets=updated
            return {"character":seat["character"]}
        check(not self.active and not self.plans,"请先暂停对局和自动计划")
        if a=="suggest":
            label=d["model"]
            if label=="demo":
                name=secrets.choice("云风林夜暮月")+secrets.choice("行隐渡舟歌野")
                return dict(name=name,avatar=secrets.randbelow(6),intro="在下"+name+"，愿以此局会友。")
            check(label in self.models,"请先选择演练或已保存的模型")
            prompt='为自己取一个中文名号，选择头像编号 0-5，写一句登场宣言。仅输出 JSON {"name":"名号","avatar":0,"intro":"一句话"}'
            reply=await self.auxiliary(d.get("club",""),self.models[label],
                [{"role":"user","content":prompt}],"拟卡")
            result=json.loads(reply)
            check(isinstance(result,dict) and set(result)=={"name","avatar","intro"},"命名结果格式无效")
            portraits.verify(self.db,None,game.Seat.model_validate(result).avatar)
            return result
        if a=="remove":
            label=d["label"]
            check(not any(r["queue"] and (any(s["model"]==label for s in r["seats"]) or
                      label in r.get("once",{}).values()) for r in self.rooms.values()),
                  "尚有未结束的房间使用该模型")
            check(not any(s["model"]==label for s in self.presets),"请先在角色库中更换绑定的模型")
            check(not any(s["model"]==label for g in self.directory.items.values() for s in g["members"]),
                  "请先更换房内角色绑定的模型")
            check(not any(g.get("presenter")==label for g in self.directory.items.values()),"请先更换房间主持")
            check(not any(label in m.get("backups",[]) for m in self.models.values()),"请先移除备用模型引用")
            updated=self.models.copy()
            m=updated.pop(label)
            self.save("models",updated)
            self.models=updated
            self.release_key(m.get("ref"))
            return {}
        raw=d["model"]
        if a=="catalog":
            raw={**raw,"model":"catalog","label":"catalog"}
        model=providers.config(raw)
        chain=model["backups"]
        check(len(set(chain))==len(chain) and all(k in self.models and k!=model["label"] for k in chain),
              "请检查备用模型顺序，不能重复或引用自身")
        old=self.models.get(model["label"],{}) if a!="catalog" else {}
        source=self.models[d["source"]] if d.get("source") else old
        secret=d.get("secret","").strip()
        if source.get("ref") and not secret and not d.get("clear"):
            check(source["url"]==model["url"] and source["protocol"]==model["protocol"],
                  "更换供应商或地址时请重新输入对应的密钥")
            model["ref"]=source["ref"]
        if a=="catalog":
            return {"ids":await asyncio.wait_for(providers.models(model,secret or None),20)}
        if model["protocol"] in ("deepseek","closeai"):
            check(secret or model.get("ref"),"请选择已保存的密钥或填写 API Key")
        if secret:
            providers.headers_for(model,secret)
        if a=="test":
            reply=await self.auxiliary(d.get("club",""),model,
                [{"role":"user","content":'只回复 {"ok":true}'}],"连通性",secret or None)
            check(reply,"模型没有返回文本")
            try:
                structured=json.loads(reply)=={"ok":True}
            except ValueError:
                structured=False
            return {"message":"连接成功 · "+("JSON 正常" if structured else "返回文本，未验证 JSON")}
        if old and (old["url"],old["protocol"],old["model"])!=(model["url"],model["protocol"],model["model"]):
            check(not any(model["label"] in m.get("backups",[]) for m in self.models.values()),
                  "请先解除备用授权再更换地址或模型")
        extra=d.get("extra",[])
        check(isinstance(extra,list) and len(extra)<=49,"每次最多添加 50 个模型")
        if d.get("new"):
            check(not old,"该名称已存在，请更换名称或编辑原连接")
        batch={model["label"]:model}
        for mid in extra:
            check(isinstance(mid,str) and mid!=model["model"],"请检查重复模型")
            prefix=model["label"].split(" · ",1)[0][:18]
            label=(prefix+" · "+mid)[:48]
            check(label not in self.models and label not in batch,"名称重复，请分批保存或更换名称")
            batch[label]=providers.config({**raw,"label":label,"model":mid,"backups":[],"retries":0})
        if secret:
            model["ref"]=secrets.token_hex(16)
            providers.credential(model["ref"],secret)
        if model.get("ref"):
            for item in batch.values():
                item["ref"]=model["ref"]
        updated={**self.models,**batch}
        try:
            self.save("models",updated)
        except Exception:
            if secret:
                providers.credential(model["ref"],"")
            raise
        self.models=updated
        self.release_key(old.get("ref"))
        return {"labels":list(batch)}

    def delete_room(self,r,d):
        rid=r["id"]
        check(rid not in self.running(),"请先暂停该房间")
        check(self.share.get("room")!=rid,"请先关闭该房间的共享")
        row=self.db.execute("SELECT body FROM data WHERE id=?",(rid,)).fetchone()
        check(row is not None,"房间已不存在")
        if d["action"]=="previewDelete":
            nonce=secrets.token_hex(16)
            revision=self.directory.items.get(r.get("club"),{}).get("revision")
            self.deletion=(rid,nonce,row[0],time.monotonic()+60,revision)
            return dict(confirm=nonce,title=r["title"],events=len(r["events"]),calls=r["calls"])
        pending=self.deletion
        self.deletion=None
        check(pending and pending[:3]==(rid,d.get("confirm"),row[0]) and time.monotonic()<pending[3],
              "房间有变化或确认已过期，请重新确认")
        group=deepcopy(self.directory.items.get(r.get("club")))
        if group:
            check(group["revision"]==pending[4],"相关角色资料变化，请重新确认")
            growth.revoke(group,rid)
            activities.invalidate(group,rid)
            group["revision"]+=1
        try:
            with self.db:
                if group:
                    clubs.write_club(self.db,group)
                deleted=self.db.execute("DELETE FROM data WHERE id=? AND body=?",(rid,row[0]))
                check(deleted.rowcount==1,"房间有变化，请重新确认")
                ledger.detach(self.db,rid)
                self.db.execute("CREATE TABLE IF NOT EXISTS deletion_audit (room TEXT, step INTEGER, at TEXT)")
                self.db.execute("INSERT INTO deletion_audit VALUES (?,?,CURRENT_TIMESTAMP)",(rid,r["step"]))
        except sqlite3.Error:
            raise ValueError("删除失败，已回滚，请检查存储") from None
        if group:
            self.directory.items[group["id"]]=group
        del self.rooms[rid]
        self.signal()
        return {}

    def audit_control(self,r,action):
        copy=deepcopy(r)
        copy.setdefault("controls",[]).append(dict(step=r["step"],by="director",action=action))
        self.persist(copy)
        r.update(copy)

    async def command(self,access,d):
        a=d["action"]
        host=access=="host"
        if not host:
            allowed=(access=="player" and a in ("say","act","support") or
                     sharing.player(access) and a=="act" or
                     access=="director" and a in ("pause","step","auto","act"))
            check(allowed and d.get("id") and d["id"]==self.share.get("room"),"没有操作权限")
        if a in activities.ACTIONS:
            return await activities.command(self,d)
        if a in ("member","create","editJournal","reflect","addPortrait","saveBoard","disclosure",
                 "deleteClub","previewClub","limits"):
            check(d.get("club") not in self.plans,"请先暂停本房计划")
        if a in ("issue","revoke"):
            check(self.share.get("room") and d["shared"]==self.share["room"],"共享已变更")
            shared=self.rooms[d["shared"]]
            role=d["role"]
            check(shared.get("club") and role in sharing.grants(shared),"授权对象已变化")
            if a=="issue":
                self.invites.issue(shared,role)
            else:
                self.invites.revoke(role)
            self.signal()
            return {}
        if a in ("journal","editJournal","reflect"):
            return await growth.command(self,d)
        if a=="disclosure":
            g=deepcopy(self.directory.items[d["club"]])
            check(g["revision"]==d["revision"],"房间已更新")
            g["disclosure"]=sharing.policy(d)
            self.directory.save(g)
            self.signal()
            return {}
        if a=="pauseAll":
            await self.stop_programs()
            tasks=list(self.workers.values())
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks,return_exceptions=True)
            self.workers.clear()
            self.active=self.worker=None
            self.signal()
            return {}
        if a=="shortcut":
            check(host and self.shortcut and d["logo"]==self.directory.logo,"请在桌面确认当前图标")
            await asyncio.to_thread(self.shortcut,self.directory.logo)
            return {"message":"已同步到众弈快捷方式"}
        if a=="logo":
            key=d["logo"]
            check(key in clubs.LOGOS,"请选择已有标志")
            with self.db:
                self.db.execute("INSERT OR REPLACE INTO preferences VALUES('logo',?)",(key,))
            self.directory.logo=key
            self.signal()
            return {}
        if a in ("previewImport","importModels"):
            check(not self.active and not self.plans,"请先暂停对局和自动计划")
            if a=="previewImport":
                return self.directory.preview(self.models)
            self.models=self.directory.transfer(self.models,d["confirm"])
            self.signal()
            return {"message":"已导入旧模型配置，未测试连接"}
        if a in ("expenses","limits"):
            key=self.directory.select(d["club"])["id"]
            if a=="limits":
                ledger.configure(self.db,key,d)
                self.capacity_changed.set()
                self.signal()
            return ledger.report(self.db,self.directory.items,key,d.get("period","day"),d.get("group","model_id"))
        if a=="saveBoard":
            result=self.directory.save_board(d)
            self.signal()
            return result
        if a=="addPortrait":
            result=self.directory.add_portrait(d)
            self.signal()
            return result
        if a in ("newClub","member"):
            result=self.directory.edit(d,self.models,self.rooms)
            self.signal()
            return result
        if a in ("previewClub","deleteClub"):
            result=self.directory.delete(d,self.rooms,self.running(),self.share.get("room"))
            if a=="deleteClub":
                self.signal()
            return result
        if a=="restart":
            check(host and self.restart is not None,"仅桌面主机可重启")
            self.restart()
            self.restart=None
            return {}
        if a in ("model","test","remove","preset","catalog","suggest"):
            return await self.settings(a,d)
        if a=="create":
            if "club" in d:
                group,r=self.directory.prepare(d,self.rooms)
                self.configure(r)
                self.directory.save_match(group,r)
                self.signal()
            else:
                r=game.create(d["setup"])
                self.configure(r)
                self.persist(r)
            self.rooms[r["id"]]=r
            return {"id":r["id"]}
        if a=="closeShare":
            await self.stop_share()
            return {}
        if a=="addresses":
            return {"ips":addresses()}
        r=self.rooms[d["id"]]
        if host and "club" in d:
            check(r.get("club",self.directory.select("")["id"])==d["club"],"对局不属于当前房间")
        if r.get("club") in self.plans:
            if a=="pause" and r["id"] in self.workers:
                await activities.stop(self,r["club"])
                return {}
            check(a=="share","请先暂停本房计划")
        if a in ("previewDelete","deleteRoom"):
            return self.delete_room(r,d)
        if a=="share":
            await self.start_share(r["id"],d["ip"])
            return {}
        if a=="pause":
            task=self.workers.get(r["id"])
            check(task,"当前未运行")
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
            self.stopped(r["id"])
            if access=="director":
                self.audit_control(r,a)
            return {}
        if a=="support":
            side=d["side"]
            check(r["mode"]=="debate" and type(side) is int and side in (-1,0,1))
            r.setdefault("support",{})[access]=side
            self.persist(r)
            return {}
        check(r["queue"],"本局已结束")
        if a=="say":
            check(r["stage"]=="chat","当前不允许插话")
            text=d["text"].strip()
            check(0<len(text)<=1500,"请输入 1 到 1500 字")
            game.add(r,-2 if host else -3,text)
            if r["id"] not in self.running():
                game.prioritize(r,text)
            elif "@" in text:
                # The current actor owns its request. Only re-order subsequent turns.
                current=r["queue"].pop(0)
                game.prioritize(r,text)
                r["queue"].insert(0,current)
        else:
            check(r["id"] not in self.running(),"请先暂停正在运行的房间")
            expected=r.get("ticket",r["step"]) if sharing.player(access) else r["step"]
            check(d.get("step")==expected,"回合已变化，请刷新后重试")
            if a in ("auto","step"):
                check(r["queue"][0] not in sharing.humans(r),"等待真人操作")
                self.configure(r)
                if access=="director":
                    self.audit_control(r,a)
                self.active=r["id"]
                self.workers[r["id"]]=self.worker=asyncio.create_task(self.run(r,a=="auto"))
                self.signal()
                return {}
            elif a=="act":
                task=game.public_room(r,access,d.get("view","self")).get("task")
                check(task,"当前不允许行动")
                override=access if r["queue"][0] not in sharing.humans(r) else None
                self.commit_turn(r,d["value"],override)
                return {}
            elif a=="bind":
                seat=d["seat"]
                check(type(seat) is int and 0<=seat<len(r["seats"]) and seat not in sharing.humans(r),"请选择 AI 席位")
                check(str(seat) not in r.get("deferred",{}),"该席已交票，下次行动前再交接")
                check(d.get("model")!="human","真人席位不能中途变更")
                check(d.get("current",r["seats"][seat]["model"])==r["seats"][seat]["model"],
                      "席位模型已变化，请重新打开")
                candidate=deepcopy(r)
                for event in candidate["events"]:
                    if event["seat"]==seat:
                        event.setdefault("credit",candidate["seats"][seat]["model"])
                scope=d.get("scope","match")
                check(scope in ("once","match","default","restore"),"请选择交接范围")
                current=candidate["seats"][seat]
                previous=candidate.setdefault("once",{})
                before=current["model"]
                if scope=="restore":
                    check(str(seat) in previous,"没有待撤销的临时交接")
                    current["model"]=previous.pop(str(seat))
                else:
                    if scope=="once":
                        previous.setdefault(str(seat),before)
                    else:
                        previous.pop(str(seat),None)
                    current["model"]=d["model"]
                candidate.setdefault("handoffs",[]).append(dict(step=r["step"],seat=seat,
                    scope=scope,source=before,target=current["model"]))
                self.configure(candidate)
                if scope=="default":
                    group=deepcopy(self.directory.items[r["club"]])
                    member=next((p for p in group["members"] if p["character"]==current["character"]),None)
                    check(member and member["model"]!="human","请核对本房角色")
                    member["model"]=d["model"]
                    self.directory.save_match(group,candidate)
                    self.signal()
                else:
                    self.persist(candidate)
                r.update(candidate)
                return {}
            elif a=="limit":
                cfg=game.Setup.model_validate({**{k:r[k] for k in game.Setup.model_fields},
                     "budget":d["budget"],"limit":d["limit"],"output":d.get("output",r["output"])})
                self.configure({**r,**cfg.model_dump()})
                candidate={**r,"limit":cfg.limit,"budget":cfg.budget,"output":cfg.output,"error":""}
                self.persist(candidate)
                r.update(candidate)
                return {}
            elif a=="judge":
                check(r["stage"]=="judge","仅在裁判阶段允许更换裁判")
                name=d["model"]
                check(name in self.models or name=="demo","请选择模型")
                s=[dict(x) for x in r["seats"]]
                s[2]["model"]=name
                self.configure({**r,"seats":s})
                r.update(seats=s,human=-1 if r["human"]==2 else r["human"],error="",attempts=0)
            elif a=="end":
                game.finish(r,"房主结束 · 未判胜负")
            else:
                raise ValueError("不支持的操作")
        self.persist(r)
        return {}

def make_app(talk,lan,origin):
    app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)

    def auth(request):
        token=request.headers.get("authorization","").removeprefix("Bearer ")
        mode=talk.access(token,lan)
        if not mode:
            raise HTTPException(401,"请重新登录")
        return mode

    @app.middleware("http")
    async def boundary(request,call_next):
        from fastapi.responses import Response
        if (request.headers.get("host")!=origin.split("//")[1] or
                request.headers.get("origin",origin)!=origin):
            return Response(status_code=403)
        if request.method=="POST":
            size=request.headers.get("content-length","")
            if not size.isdigit() or int(size)>MAX_BODY:
                return Response(status_code=413)
        response=await call_next(request)
        response.headers.update({"Cache-Control":"no-store","X-Content-Type-Options":"nosniff",
            "Content-Security-Policy":"default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; connect-src 'self' "+origin.replace("http","ws",1)+"; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"})
        return response

    @app.get("/")
    async def index():
        return FileResponse(ROOT/"index.html")

    @app.get("/api/state")
    async def state(request:Request,room:str="",view:str="self",club:str=""):
        return talk.snapshot(auth(request),room,view,club)

    @app.get("/api/portraits")
    async def portrait_images(request:Request,club:str=""):
        try:
            return talk.portrait_images(auth(request),club)
        except ValueError:
            raise HTTPException(404,"无法查看头像库")

    @app.post("/api/claim")
    async def claim(request:Request):
        if not lan:
            raise HTTPException(403)
        try:
            async with talk.lock:
                code=request.headers.get("authorization","").removeprefix("Bearer ")
                token=talk.invites.claim(code)
                talk.signal()
                return {"token":token}
        except ValueError:
            raise HTTPException(401,"邀请无效")

    @app.post("/api/do")
    async def execute(request:Request):
        auth(request)
        try:
            data=await request.json()
            async with talk.lock:
                return await talk.command(auth(request),data)
        except HTTPException:
            raise
        except (KeyError,TypeError,AttributeError,ValidationError,IndexError,OverflowError):
            raise HTTPException(400,"请检查必填内容、长度、成员数量及数值范围")
        except ValueError as exc:
            raise HTTPException(400,str(exc) if type(exc) is ValueError else "响应格式错误")
        except sqlite3.Error:
            raise HTTPException(400,"存档读写失败，请检查文件后重试")
        except (OSError,httpx.HTTPError):
            raise HTTPException(400,"连接或监听失败，请检查地址和网络")

    @app.websocket("/events")
    async def events(ws:WebSocket):
        if ws.headers.get("origin")!=origin:
            return await ws.close()
        await ws.accept()
        event=asyncio.Event()
        try:
            token=await asyncio.wait_for(ws.receive_text(),5)
            talk.clients.add(event)
            sent=None
            while (access:=talk.access(token,lan)):
                event.clear()
                rev=talk.snapshot(access,"","self")["rev"] if lan else talk.revision
                if rev!=sent:
                    await ws.send_json({"rev":rev})
                    sent=rev
                received=asyncio.create_task(ws.receive())
                changed=asyncio.create_task(event.wait())
                try:
                    done,_=await asyncio.wait([received,changed],timeout=8,return_when=asyncio.FIRST_COMPLETED)
                    if received in done:
                        return
                finally:
                    received.cancel()
                    changed.cancel()
            await ws.close(code=4001)
        except Exception:
            pass
        finally:
            talk.clients.discard(event)

    @app.get("/{asset}")
    async def assets(asset:str):
        if asset not in ("ui.js","style.css","app.js","characters.js","club.js","club.css","portraits.js","boards.js","ledger.js","growth.js","activities.js",
                          *(f"logo-{key}.svg" for key in clubs.LOGOS)):
            raise HTTPException(404)
        return FileResponse(ROOT/asset)
    return app
