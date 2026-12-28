"""Opt-in wolf aftertalk. No private journals, system transcripts or model reasoning."""
from engine import check

OUTPUT=800
MAX_TURNS=36
DEFAULT_TURNS=12
BATCH=3
MAX_TEXT=400


def allowed(g,opt,lines):
    check(opt.exchange and g.get("review_scope")!="outcome","请先开启桌边交流和复盘材料")
    check(len(lines)<opt.turns,"本局交流已达上限")


def post(g,opt,lines,text):
    allowed(g,opt,lines)
    check(isinstance(text,str) and 0<len(text.strip())<=MAX_TEXT,"请输入 1 至 400 字")
    lines.append(dict(seat=-1,name="房主",text=text.strip(),refs=[]))


def lineup(g,roster,lines,opt,seat):
    allowed(g,opt,lines)
    people={0:dict(seat=0,name=g["gm"],model=g.get("presenter","demo"))}
    for s in roster:
        if s["ai"]:
            people[s["seat"]]={k:s[k] for k in ("seat","name","model")}
    if seat is not None:
        check(type(seat) is int and seat in people,"请选择白泽或本局 AI")
        return [people[seat]]
    order=list(people)
    last=next((x["seat"] for x in reversed(lines) if x["seat"] in people),None)
    start=order.index(last)+1 if last is not None else 1
    rotated=order[start:]+order[:start]
    return [people[i] for i in rotated[:min(BATCH,opt.turns-len(lines))]]


def request(s,facts,lines):
    role="你是中立主持白泽。梳理争议，区分猜测和确凿记录。" if not s["seat"] else (
        f"你是参赛的{s['seat']}号。用第一人称回应质疑、承认误判或追问另一席。不要替他人回答。")
    task=(role+"结合对谈的最新问题和原局记录，用中文说一句具体的赛后发言。"
          "不要复述私聊原文。只给 JSON " '{"text":"400字以内","refs":[1]}，引用1到6个原局事件ref。')
    conversation=[{k:v for k,v in x.items() if k in ("seat","name","text","refs")} for x in lines]
    return task,dict(facts,conversation=conversation)
