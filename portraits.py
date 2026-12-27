"""Fixed-size avatar pixels only. Never open a client path or serve uploaded files."""
import base64
import binascii
import secrets
import struct
import zlib

from journal import check

BUILTINS = 6
SIDE = 96
MAX_PORTRAITS = 64
MAX_NAME = 20
MAX_ID = 2**31-1
STRIDE = SIDE * 4


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS portraits(
        id INTEGER PRIMARY KEY, club TEXT NOT NULL REFERENCES clubs(id),
        name TEXT NOT NULL, png BLOB NOT NULL, UNIQUE(club,name))""")


def chunk(tag, payload):
    return (struct.pack(">I", len(payload)) + tag + payload +
            struct.pack(">I", zlib.crc32(tag + payload)))


def png_from_pixels(encoded):
    try:
        pixels = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error, TypeError):
        raise ValueError("头像像素数据无效") from None
    check(len(pixels) == STRIDE * SIDE and any(pixels[3::4]), "请使用有效的非全透明头像")
    header = struct.pack(">IIBBBBB", SIDE, SIDE, 8, 6, 0, 0, 0)
    raw = b"".join(b"\0" + pixels[i:i+STRIDE] for i in range(0, len(pixels), STRIDE))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def catalog(db, club):
    return [dict(id=i, name=name) for i, name in db.execute(
        "SELECT id,name FROM portraits WHERE club=? ORDER BY name", (club,))]


def verify(db, club, avatar):
    if avatar >= BUILTINS:
        check(club and db.execute("SELECT 1 FROM portraits WHERE club=? AND id=?",
                                 (club, avatar)).fetchone(), "请选择本房头像")


def insert(db, club, name, pixels):
    check(isinstance(name, str) and 0 < len(name.strip()) <= MAX_NAME, "请填写头像名称")
    name = name.strip()
    items = catalog(db, club)
    check(len(items) < MAX_PORTRAITS, "本房头像库已满")
    check(all(p["name"] != name for p in items), "本房已有同名头像")
    png = png_from_pixels(pixels)
    avatar = BUILTINS + secrets.randbelow(MAX_ID - BUILTINS)
    db.execute("INSERT INTO portraits VALUES(?,?,?,?)", (avatar, club, name, png))
    return avatar


def images(db, club, allowed=None):
    if not club:
        return {}
    ids = [p["id"] for p in catalog(db, club)] if allowed is None else allowed
    result = {}
    for avatar in set(ids):
        if avatar < BUILTINS:
            continue
        row = db.execute("SELECT png FROM portraits WHERE club=? AND id=?", (club, avatar)).fetchone()
        if row:
            result[str(avatar)] = "data:image/png;base64," + base64.b64encode(row[0]).decode("ascii")
    return result
