"""HTTP and WebSocket boundaries shared between WebView2 and scoped LAN clients."""
import asyncio
from pathlib import Path
import sqlite3

from fastapi import FastAPI, Request, WebSocket, HTTPException
from fastapi.responses import FileResponse
from pydantic import ValidationError
import httpx
import clubs

ROOT = Path(__file__).resolve().parent / "web"
MAX_BODY = 65536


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
            detail=str(exc) if type(exc) is ValueError else "响应格式错误"
            if lan and detail.startswith("请重新配置模型"):
                detail="请联系房主检查连接"
            if detail.startswith(("回合已变化","交接已变化","席位模型已变化")):
                raise HTTPException(409,detail)
            raise HTTPException(400,detail)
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
        if asset not in ("debrief.js","wolfHistory.js","wolf.js","wolf.css","ui.js","style.css","app.js","characters.js","club.js","club.css","portraits.js","boards.js","ledger.js","growth.js","activities.js",
                          *(f"logo-{key}.svg" for key in clubs.LOGOS)):
            raise HTTPException(404)
        return FileResponse(ROOT/asset)
    return app
