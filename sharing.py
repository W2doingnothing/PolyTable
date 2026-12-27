"""Ephemeral LAN invitations and scoped reconnect grants."""
import secrets
import time

from journal import check

LIFETIME=12*3600
INVITE_SECONDS=15*60
MANAGERS=("god","director")


def humans(r):
    return [i for i,s in enumerate(r["seats"]) if s["model"]=="human"]


def player(access):
    return access.startswith("seat.") and access[5:].isdigit()


def actor(r,access):
    if player(access):
        i=int(access[5:])
        return i if i in humans(r) and i!=r["human"] else -1
    return r["human"] if access in ("host","player") else -1


def grants(r):
    choices={"seat."+str(i):f'{i+1} 号 · {r["seats"][i]["name"]}' for i in humans(r) if i!=r["human"]}
    if r["human"]<0:
        choices.update(god="全知观众",director="导演")
    return choices


class Invitations:
    def __init__(self):
        self.pending={}
        self.sessions={}
        self.options={}

    def revoke(self,role):
        if role=="director":
            self.options.clear()
        self.pending.pop(role,None)
        self.sessions.pop(role,None)

    def issue(self,r,role):
        check(role in grants(r),"不可授予该权限")
        self.revoke(role)
        self.pending[role]=("in."+secrets.token_urlsafe(18),time.monotonic()+INVITE_SECONDS)

    def claim(self,code):
        check(isinstance(code,str) and code.isascii(),"口令无效")
        for role,(candidate,until) in self.pending.items():
            if secrets.compare_digest(candidate,code) and time.monotonic()<until:
                del self.pending[role]
                token=secrets.token_urlsafe(32)
                self.sessions[role]=(token,time.monotonic()+LIFETIME)
                return token
        raise ValueError("口令已用、无效或过期，请联系房主重发")

    def access(self,token):
        if token and token.isascii():
            for role,(current,until) in self.sessions.items():
                if secrets.compare_digest(current,token) and time.monotonic()<until:
                    return role

    def display(self,r):
        result=[]
        for role,title in grants(r).items():
            code,until=self.pending.get(role,("",0))
            result.append(dict(role=role,title=title,invite=code if time.monotonic()<until else "",
                               claimed=time.monotonic()<self.sessions.get(role,("",0))[1]))
        return result

def policy(command):
    p=command["policy"]
    check(isinstance(p,dict) and set(p)=={"models","ask","tell"} and
          p["models"] in ("hidden","own","all") and
          all(type(p[k]) is bool for k in ("ask","tell")),"模型展示设置无效")
    return p.copy()


def knows(r,viewer,subject):
    scope=r.get("disclosure",{}).get("models","hidden")
    return scope=="all" or (scope=="own" and subject==viewer and viewer>=0)


def disclosed(r,viewer,subject):
    if not knows(r,viewer,subject):
        return ""
    return r.get("display",{}).get(str(subject),"")
