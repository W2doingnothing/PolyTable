"""Desktop launcher. The owner credential travels only in the webview URL fragment."""
import argparse
import asyncio
import os
import threading
import tempfile
from pathlib import Path
import sys
import time
import traceback
from server import Talk, listener, runner, make_app
from version import NAME, VERSION


async def serve(folder,ready,stop):
    talk=Talk(folder)
    sock=listener("127.0.0.1")
    origin="http://127.0.0.1:"+str(sock.getsockname()[1])
    server=runner(make_app(talk,False,origin))
    task=asyncio.create_task(server.serve(sockets=[sock]))
    try:
        while not server.started:
            if task.done():
                await task
                raise RuntimeError("本机服务启动失败")
            await asyncio.sleep(.03)
        ready(origin+"/#"+talk.owner)
        while not stop.is_set() and not task.done():
            await asyncio.sleep(.1)
    finally:
        server.should_exit=True
        await talk.shutdown()
        await task


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--smoke",action="store_true")
    parser.add_argument("--test-server",action="store_true")
    args=parser.parse_args()
    test=args.smoke or args.test_server
    folder=Path(tempfile.mkdtemp(prefix="talk-check-")) if test else Path(os.environ["LOCALAPPDATA"])/"Talk"
    folder.mkdir(exist_ok=True,parents=True)
    stop=threading.Event()
    if args.test_server:
        asyncio.run(serve(folder,lambda url:print(url,flush=True),stop),loop_factory=asyncio.SelectorEventLoop)
        return
    if not test:
        import msvcrt
        guard=open(folder/"instance.lock","a+b")
        try:
            msvcrt.locking(guard.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0,"围谈已在运行，请切回当前窗口。",NAME,64)
            return
    import webview
    webview.settings["ALLOW_DOWNLOADS"]=True
    import queue
    address=queue.Queue()
    def backend():
        try:
            asyncio.run(serve(folder,address.put,stop),loop_factory=asyncio.SelectorEventLoop)
        except Exception as e:
            address.put(e)
    thread=threading.Thread(target=backend,daemon=True)
    thread.start()
    ok=[]
    try:
        url=address.get(timeout=12)
        if isinstance(url,Exception):
            raise url
        win=webview.create_window(f"{NAME}  v{VERSION}",url,width=1350,height=860,
                                  min_size=(800,600),hidden=args.smoke)
        def smoke():
            try:
                started=False
                for _ in range(85):
                    time.sleep(.2)
                    if not started and win.evaluate_js("Boolean(document.querySelector('.choice'))"):
                        win.evaluate_js("document.querySelector('.choice').click()")
                        win.evaluate_js("document.querySelector('#create button[type=submit]').click()")
                        started=True
                    elif started and win.evaluate_js("Boolean(document.querySelector('.chat'))"):
                        ok.append(True)
                        return
            finally:
                win.destroy()
        webview.start(smoke if args.smoke else None,gui="edgechromium",private_mode=True)
    finally:
        stop.set()
        thread.join(timeout=6)
    if args.smoke:
        if not ok:
            raise RuntimeError("WebView2 未载入工作台")
        if sys.stdout:
            print("Desktop OK")


if __name__=="__main__":
    try:
        main()
    except Exception:
        if sys.stderr:
            traceback.print_exc()
        else:
            import ctypes
            if "--smoke" not in sys.argv:
                ctypes.windll.user32.MessageBoxW(0,"无法启动工作台，请检查 WebView2 运行环境。",NAME,16)
        sys.exit(1)
