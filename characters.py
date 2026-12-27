"""Stable characters and bounded per-seat memories derived from completed room snapshots."""
import hashlib
import secrets

MEMORY_LIMIT=6


def legacy_id(namespace,index):
    return hashlib.sha256(f"{namespace}:{index}".encode()).hexdigest()[:24]


def upgrade(presets,rooms):
    # Lazy, in-memory defaults. Names alone never establish identity across old games.
    for index,p in enumerate(presets):
        p.setdefault("character",legacy_id("legacy-preset",index))
        p.setdefault("intro","")
    for r in rooms.values():
        r.setdefault("memory","arena")
        for i,s in enumerate(r["seats"]):
            s.setdefault("character",legacy_id(r["id"],i))
            s.setdefault("intro","")


def assign(seats):
    for s in seats:
        if not s["character"]:
            s["character"]=secrets.token_hex(12)


def standings(matches,club):
    """Host-only public outcomes. Rebuild from this room so a deleted match stops counting."""
    results={}
    for match in matches:
        if match.get("club")!=club or match["stage"]!="finished" or not match.get("winners"):
            continue
        for i,seat in enumerate(match["seats"]):
            record=results.setdefault(seat["character"],{})
            total=record.setdefault(match["mode"],dict(wins=0,games=0))
            total["games"]+=1
            total["wins"]+=int(i in match["winners"])
    return results


def summarize(rooms,current,i):
    if not current.get("club") and current.get("memory")!="jianghu":
        return []
    who=current["seats"][i]["character"]
    if not who:
        return []
    summaries=[]
    for r in reversed(rooms.values()):
        if (r["id"]==current["id"] or r.get("club")!=current.get("club") or
                (not current.get("club") and r.get("memory")!="jianghu") or
                not r.get("winners") or r["stage"]!="finished"):
            continue
        seat=next((n for n,s in enumerate(r["seats"]) if s["character"]==who),None)
        if seat is None:
            continue
        outcome="胜" if seat in r["winners"] else "负"
        opponents={}
        for source,target in r.get("conflicts",[]):
            if target==seat:
                name=r["seats"][source]["name"]
                opponents[name]=opponents.get(name,0)+1
        notes="、".join(f"{name} 对你采取过 {count} 次敌对行动" for name,count in opponents.items())
        summaries.append(("狼人杀" if r["mode"]=="wolf" else "三方对阵")+" · "+outcome+
                         (" · 值得提防："+notes if notes else ""))
        if len(summaries)>=MEMORY_LIMIT:
            break
    return summaries
