"""Apply only explicit model grants. Do not expose provider accounts to LAN clients."""
from copy import deepcopy
import secrets

import sharing
from journal import check


def authorize(models,labels):
    check(isinstance(labels,list) and all(label in models for label in labels),"模型授权清单无效")
    options={}
    for label in labels:
        m=models[label]
        check(not m.get("backups"),"导演备选需使用未绑定自动备用列表的模型")
        options[secrets.token_hex(12)]=(label,m)
    return options


def available(app):
    return [{"key":key,"model":m["model"]} for key,(label,m) in app.invites.options.items()
            if app.models.get(label) is m]


def grant(app,r,d):
    check(d.get("scope") in ("once","match"),"仅支持本步或本局交接")
    check(d.get("revision")==len(r.get("handoffs",[])),"交接已变化，请刷新")
    label,model=app.invites.options.get(d.get("key"),(None,None))
    check(label and app.models.get(label) is model,"房主未授权此模型")
    return dict(model=label,scope=d["scope"],seat=d["seat"])


def apply(self,r,d,access):
    if access=="director":
        d=grant(self,r,d)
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
        by=access,scope=scope,source=before,target=current["model"]))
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
