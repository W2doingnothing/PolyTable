"""Room identities, room-local rosters and isolated 0.2 storage."""
from contextlib import closing
from copy import deepcopy
import json
import re
import secrets
import sqlite3
import time

import characters
import engine
import providers
import portraits
import werewolf
import ledger
from engine import check

DATABASE = "polytable.sqlite"
LEGACY = "talk.sqlite"
LOGOS = dict(zip("ABCDEF", ("合桌", "啸月", "藏面", "笑骰", "观棋", "回马")))
DEFAULT_LOGO = "A"
ROOM_NAME_LIMIT = 40
GM = "白泽"


def seat_order(seats, previous):
    """Shuffle once, then repair fixed points against the last retained match."""
    order = list(range(len(seats)))
    rng = secrets.SystemRandom()
    rng.shuffle(order)
    stuck = [i for i, j in enumerate(order) if i < len(previous)
             and seats[j].get("character") == previous[i]["character"]]
    if len(stuck) == 1:
        stuck.append(rng.choice([i for i in order if i != stuck[0]]))
    if stuck:
        # Unique character IDs guarantee that a different occupant is valid.
        rng.shuffle(stuck)
        displaced = [order[i] for i in stuck]
        for i, j in zip(stuck, displaced[1:]+displaced[:1]):
            order[i] = j
    return order


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False)


def store(db, key, obj):
    db.execute("INSERT INTO data VALUES (?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body",
               (key, encode(obj)))
    if isinstance(obj,dict) and obj.get("id")==key and obj.get("records"):
        ledger.save(db,obj,len(obj["records"]),obj["records"][-1])


def club(name):
    check(isinstance(name, str) and 0 < len(name.strip()) <= ROOM_NAME_LIMIT, "请填写房间名称")
    return dict(id=secrets.token_hex(12), name=name.strip(), gm=GM, members=[], inactive=[], revision=0)


def write_club(db, group):
    db.execute("INSERT INTO clubs VALUES(?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body",
               (group["id"], encode(group)))


def open_store(folder):
    db = sqlite3.connect(folder / DATABASE)
    db.execute("PRAGMA foreign_keys=ON")
    try:
        with db:
            db.execute("CREATE TABLE IF NOT EXISTS data(id TEXT PRIMARY KEY, body TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS clubs(id TEXT PRIMARY KEY, body TEXT NOT NULL)")
            portraits.initialize(db)
            db.execute("CREATE TABLE IF NOT EXISTS preferences(id TEXT PRIMARY KEY, value TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS imported(ref TEXT PRIMARY KEY)")
            if not db.execute("SELECT 1 FROM clubs LIMIT 1").fetchone():
                write_club(db, club("月下俱乐部"))
        return db
    except Exception:
        db.close()
        raise


def logo(db):
    row = db.execute("SELECT value FROM preferences WHERE id='logo'").fetchone()
    return row[0] if row and row[0] in LOGOS else DEFAULT_LOGO


def read_legacy(folder):
    path = folder / LEGACY
    check(path.is_file(), "没有找到围谈模型库")
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)) as old:
        old.execute("PRAGMA query_only=ON")
        row = old.execute("SELECT body FROM data WHERE id='models'").fetchone()
    raw = json.loads(row[0]) if row else {}
    check(isinstance(raw, dict), "无法识别旧模型库")
    models = {}
    for key, item in raw.items():
        fields = {k: item[k] for k in providers.Model.model_fields if k in item}
        model = providers.config(fields)
        check(model["label"] == key and model["url"] == item["url"], "旧模型名称或地址需要核对")
        if ref := item.get("ref"):
            check(isinstance(ref, str) and re.fullmatch("[0-9a-f]{32}", ref), "旧凭据引用无效")
            model["ref"] = ref
        models[key] = model
    return models


class Directory:
    def __init__(self, db, folder):
        self.db, self.folder = db, folder
        self.items = {k: json.loads(v) for k,v in db.execute("SELECT id,body FROM clubs ORDER BY rowid")}
        self.pending = self.deletion = None
        self.logo = logo(db)

    def preview(self, existing):
        check(not self.db.execute("SELECT 1 FROM preferences WHERE id='imported'").fetchone(),
              "旧模型库已经导入")
        models = read_legacy(self.folder)
        check(models, "旧库没有模型")
        nonce = secrets.token_hex(16)
        self.pending = (nonce, models)
        return dict(confirm=nonce, labels=list(models), conflicts=sorted(models.keys() & existing.keys()))

    def transfer(self, existing, nonce):
        pending, self.pending = self.pending, None
        check(pending and pending[0] == nonce, "请重新预览")
        models = read_legacy(self.folder)
        check(models == pending[1], "旧模型库已变化，请重新预览")
        check(not models.keys() & existing.keys(), "存在重名模型，已取消全部导入")
        updated = {**existing, **models}
        with self.db:
            self.db.execute("INSERT INTO preferences VALUES('imported',CURRENT_TIMESTAMP)")
            self.db.executemany("INSERT OR IGNORE INTO imported VALUES(?)",
                                [(m["ref"],) for m in models.values() if m.get("ref")])
            store(self.db, "models", updated)
        return updated

    def can_import(self):
        return (self.folder / LEGACY).is_file() and not self.db.execute(
            "SELECT 1 FROM preferences WHERE id='imported'").fetchone()

    def select(self, key):
        check(not key or key in self.items, "房间不存在，请重新选择")
        return self.items[key] if key else next(iter(self.items.values()))

    def save(self, group):
        group["revision"] += 1
        with self.db:
            write_club(self.db, group)
        self.items[group["id"]] = group

    def save_board(self,command):
        group=deepcopy(self.items[command["club"]])
        check(command["revision"]==group["revision"],"房间已变化，请重新打开")
        name=command["name"].strip()
        boards=group.setdefault("boards",{})
        check(0<len(name)<=32 and name not in boards and len(boards)<40,"请换一个板型名称或检查数量上限")
        raw=command.get("board")
        check(isinstance(raw,dict),"缺少板型")
        boards[name]=werewolf.board(raw.get("size"),raw)
        self.save(group)
        return {}

    def add_portrait(self, command):
        group = deepcopy(self.items[command["club"]])
        check(command["revision"] == group["revision"], "房间资料已变化，请重新打开")
        group["revision"] += 1
        with self.db:
            avatar = portraits.insert(self.db, group["id"], command["name"], command["pixels"])
            write_club(self.db, group)
        self.items[group["id"]] = group
        return {"avatar": avatar}

    def edit(self, command, models, matches):
        if command["action"] == "newClub":
            g = club(command["name"])
            check(all(v["name"] != g["name"] for v in self.items.values()), "房间名称已存在")
        else:
            g = deepcopy(self.items[command["club"]])
            check(command["revision"] == g["revision"], "房间资料已变化，请重新打开")
            proposed=command["seat"].copy()
            if not proposed.get("name","").strip():
                used={s["name"] for s in g["members"]}
                proposed["name"]=next(f"新客{j}" for j in range(1,len(used)+2) if f"新客{j}" not in used)
            seat = engine.Seat.model_validate(proposed).model_dump()
            check(seat["model"] in ("demo","human") or seat["model"] in models, "模型不存在")
            portraits.verify(self.db, g["id"], seat["avatar"])
            members = g["members"]
            if seat["character"]:
                check(any(p["character"] == seat["character"] for p in members), "请选择本房间角色")
            else:
                characters.assign([seat])
            cid = seat["character"]
            inactive = g.setdefault("inactive", [])
            if command.get("active", True):
                check(cid not in g.get("archived",[]),"请先恢复归档")
                if cid in inactive:
                    inactive.remove(cid)
            elif cid not in inactive:
                check(not any(m.get("club") == g["id"] and m["queue"]
                          and any(s["character"] == cid for s in m["seats"]) for m in matches.values()),
                      "该角色仍在对局中，结束后可停用")
                inactive.append(cid)
            check(not any(p["name"] == seat["name"] and p["character"] != seat["character"]
                          for p in members), "本房已有同名角色")
            for i, p in enumerate(members):
                if p["character"] == seat["character"]:
                    members[i] = seat
                    break
            else:
                members.append(seat)
        self.save(g)
        return {"club": g["id"]}

    def prepare(self, command, matches):
        g = deepcopy(self.items[command["club"]])
        check(command["revision"] == g["revision"], "房间已变化，请刷新后开局")
        check(not any(r.get("club") == g["id"] and r["queue"] for r in matches.values()),
              "本房已有未结束对局，请先续局或结束")
        cfg = dict(command["setup"], memory="arena")
        check(cfg["mode"] in ("wolf", "clash"), "仅支持桌游")
        board = cfg.pop("board", None)
        check(not board or cfg["mode"]=="wolf","仅狼人杀可指定板型")
        remote=cfg.pop("remote_only",False)
        check(type(remote) is bool,"请选择真人席位归属")
        shuffle = cfg.pop("shuffle", False)
        check(type(shuffle) is bool, "请选择排座方式")
        cfg = engine.Setup.model_validate(cfg).model_dump()
        existing = {m["character"] for m in g["members"]}
        names = {m["name"] for m in g["members"]}
        for p in cfg["seats"]:
            if p.get("character"):
                check(p["character"] in existing, "角色不属于当前房间")
                check(p["character"] not in g.get("inactive", []), "请先激活所选角色")
        order = list(range(len(cfg["seats"])))
        local=next((j for j,s in enumerate(cfg["seats"]) if not remote and s["model"]=="human"),None)
        if shuffle:
            previous = next((r["seats"] for r in reversed(matches.values())
                             if r.get("club") == g["id"]), [])
            order = seat_order(cfg["seats"], previous)
            cfg["seats"] = [cfg["seats"][j] for j in order]
        match = engine.create(cfg, board=board, multiplayer=True, portrait_ids={p["id"] for p in portraits.catalog(self.db, g["id"])})
        match["shuffle"] = shuffle
        match["human"]=order.index(local) if local is not None else -1
        match["ticket"]=secrets.randbits(48)
        # Seat assignment never rewrites the user's roster order.
        for _, p in sorted(zip(order, match["seats"])):
            if p["character"] not in existing:
                check(p["name"] not in names, "已有同名角色，请从本房选择")
                g["members"].append(p.copy())
            else:
                check(not any(m["name"] == p["name"] and m["character"] != p["character"]
                              for m in g["members"]), "本局名号与其他角色冲突")
        match.update(club=g["id"], gm=g["gm"],disclosure=g.get("disclosure",{}))
        return g, match

    def save_match(self, group, match):
        group["revision"] += 1
        with self.db:
            write_club(self.db, group)
            store(self.db, match["id"], match)
        self.items[group["id"]] = group

    def delete(self, command, matches, active, shared):
        key = command["club"]
        group = self.items[key]
        related = {k:r for k,r in matches.items() if r.get("club") == key}
        check(not related.keys() & set(active) and shared not in related, "请先暂停本房对局并关闭共享")
        if command["action"] == "previewClub":
            nonce = secrets.token_hex(16)
            self.deletion = (nonce, key, group["revision"], deepcopy(related), time.monotonic()+60)
            return dict(confirm=nonce, name=group["name"], members=len(group["members"]),
                        portraits=len(portraits.catalog(self.db,key)), count=len(related))
        pending, self.deletion = self.deletion, None
        check(pending and pending[:4] == (command["confirm"], key, group["revision"], related)
              and pending[4] > time.monotonic(), "房间已变化，请重新确认")
        replacement = club("月下俱乐部") if len(self.items) == 1 else None
        with self.db:
            for mid, match in related.items():
                cursor = self.db.execute("DELETE FROM data WHERE id=? AND body=?", (mid, encode(match)))
                check(cursor.rowcount == 1, "对局已变更，请重新确认")
                ledger.detach(self.db,mid)
            ledger.forget_club(self.db,key)
            self.db.execute("DELETE FROM portraits WHERE club=?", (key,))
            cursor = self.db.execute("DELETE FROM clubs WHERE id=? AND body=?", (key, encode(group)))
            check(cursor.rowcount == 1, "房间已变更，请重新确认")
            self.db.execute("CREATE TABLE IF NOT EXISTS club_audit(id TEXT, matches INTEGER, at TEXT)")
            self.db.execute("INSERT INTO club_audit VALUES(?,?,CURRENT_TIMESTAMP)", (key, len(related)))
            if replacement:
                write_club(self.db, replacement)
        for mid in related:
            del matches[mid]
        del self.items[key]
        if replacement:
            self.items[replacement["id"]] = replacement
        return {"club": self.select("")["id"]}
