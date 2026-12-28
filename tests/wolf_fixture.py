"""Serve only a synthetic last ballot from a reopened temporary database."""
import asyncio
from pathlib import Path
import sys
import tempfile
import threading
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import engine
import main
import werewolf
from test_polytable import setup


async def serve(folder):
    app=main.Talk(folder)
    try:
        group=app.directory.select("")
        cfg=setup(18)
        cfg["board"]=werewolf.recommendation(18)
        cfg["seats"][16]["model"]="human"
        with patch("engine.secrets.SystemRandom.shuffle"):
            key=await app.command("host",dict(action="create",club=group["id"],
                                  revision=group["revision"],setup=cfg))
        r=app.rooms[key["id"]]
        r.update(stage="day",queue=list(range(18)))
        for i in range(18):
            app.commit_turn(r,{"text":f"第 {i+1} 席公开发言"})
        # Simulate the remaining voter after a restored batch.
        r["queue"][-2:]=[17,16]
        for i in range(17):
            app.commit_turn(r,{"target":18 if i<15 else 0})
        assert r["queue"]==[16] and len(r["pending"])==17
        if "review" in sys.argv:
            r.update(winners=[0],pending={})
            engine.finish(r,"狼人胜利","合成结局")
            app.persist(r)
    finally:
        await app.shutdown()
    stop=threading.Event()

    def watch_pipe():
        sys.stdin.buffer.read()
        stop.set()

    threading.Thread(target=watch_pipe,daemon=True).start()
    await main.serve(folder,lambda url,logo:print(url,flush=True),stop)


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as folder:
        asyncio.run(serve(Path(folder)),loop_factory=asyncio.SelectorEventLoop)
