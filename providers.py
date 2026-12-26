"""Chat Completions, Ollama and an explicitly offline rehearsal player."""
import ctypes as c
from ctypes import wintypes as w
import json
import ssl
from functools import lru_cache
import certifi
from urllib.parse import urlsplit
from typing import Literal
import httpx
from pydantic import Field
from engine import Spec, check, nomination, PAIRS


class Credential(c.Structure):
    _fields_ = [("flags",w.DWORD),("kind",w.DWORD),("target",w.LPWSTR),
                ("comment",w.LPWSTR),("changed",w.FILETIME),("size",w.DWORD),
                ("blob",c.c_void_p),("persist",w.DWORD),("count",w.DWORD),
                ("attributes",c.c_void_p),("alias",w.LPWSTR),("user",w.LPWSTR)]


def credential(ref, value=None):
    if not ref:
        return ""
    name = "Talk/model/"+ref
    api = c.WinDLL("advapi32",use_last_error=True)
    if value is None:
        out = c.POINTER(Credential)()
        check(api.CredReadW(name,1,0,c.byref(out)), "无法读取 Windows 凭据，请重新保存密钥")
        try:
            return c.string_at(out.contents.blob,out.contents.size).decode()
        finally:
            api.CredFree(out)
    if value=="":
        api.CredDeleteW(name,1,0)
        return
    raw = value.encode()
    buf = c.create_string_buffer(raw)
    item = Credential(kind=1,target=name,user="Talk",size=len(raw),
                      blob=c.cast(buf,c.c_void_p),persist=2)
    check(api.CredWriteW(c.byref(item),0),"无法写入 Windows 凭据管理器")


class Model(Spec):
    label: str = Field(min_length=1,max_length=48)
    protocol: Literal["openai","ollama","closeai","deepseek"]
    thinking: bool = False
    url: str = Field(max_length=500)
    model: str = Field(min_length=1,max_length=180)
    stream: bool = True
    input_price: float | None = Field(None,ge=0,le=1000000)
    output_price: float | None = Field(None,ge=0,le=1000000)


PRESETS = {
    "closeai": {"name":"CloseAI 中转","url":"https://api.openai-proxy.org/v1"},
    "deepseek": {"name":"DeepSeek 官方","url":"https://api.deepseek.com","model":"deepseek-flash"},
    "openai": {"name":"自定义兼容接口","url":"https://api.openai.com/v1"},
    "ollama": {"name":"Ollama 本地","url":"http://127.0.0.1:11434"},
}


def local(url):
    host = urlsplit(url).hostname
    return host in ("127.0.0.1","::1","localhost")


def config(data):
    m = Model.model_validate(data).model_dump()
    m["url"]=m["url"].rstrip("/")
    check(not any(c.isspace() or c=='\\' for c in m["url"]), "服务地址不能包含空白或反斜杠")
    u=urlsplit(m["url"])
    check(u.hostname and not (u.username or u.password or u.query or u.fragment) and
          (u.scheme=="https" or u.scheme=="http" and local(m["url"])),
          "请输入 HTTPS 地址，本机服务可使用 http://127.0.0.1")
    if m["protocol"] in ("closeai","deepseek"):
        m["url"]=m["url"].removesuffix("/chat/completions").removesuffix("/models")
        if m["protocol"]=="closeai" and not urlsplit(m["url"]).path:
            m["url"]+="/v1"
        if m["protocol"]=="deepseek":
            check(m["url"] in ("https://api.deepseek.com","https://api.deepseek.com/v1"),
                  "DeepSeek 官方连接只接受官方服务地址，转发请用自定义兼容接口")
    check(m["label"] not in ("demo","human"),"名称已保留")
    return m


@lru_cache(maxsize=1)
def tls_context():
    return ssl.create_default_context(cafile=certifi.where())


def headers_for(m,key):
    if key is None:
        key=credential(m.get("ref"))
    if m["protocol"] in ("deepseek","closeai"):
        check(key,"请填写此服务的 API Key")
    check(not key or (key.isascii() and key.isprintable() and " " not in key),"密钥格式错误")
    return {"Authorization":"Bearer "+key} if key else {}


def check_response(code):
    if code==200:
        return
    hint={401:"检查 API Key 和服务地址是否属于同一平台",402:"请检查账户余额",
          403:"检查密钥的分组与模型授权",404:"请核对服务地址、接口路径和模型 ID",
          429:"请求受限，请检查配额或稍后再试"}.get(code,"请检查模型、参数和流式选项")
    raise ValueError(f"模型接口 HTTP {code}，{hint}")


# Do not show a provider's raw message: it may contain private request data.
MAX_ERROR_BYTES = 16384
SAFE_ERROR_PARAMS = frozenset(("max_tokens","max_completion_tokens","stream","stream_options","model","reasoning_effort"))
SAFE_ERROR_CODES = frozenset(("unsupported_parameter","unsupported_value","model_not_found","invalid_request_error"))


async def check_completion_response(res):
    if res.status_code == 400:
        try:
            body = bytearray()
            async for chunk in res.aiter_bytes(chunk_size=4096):
                body.extend(chunk)
                if len(body) > MAX_ERROR_BYTES:
                    break
            else:
                value = json.loads(body)
                error = value.get("error") if isinstance(value,dict) else None
                if isinstance(error,dict):
                    param,code = error.get("param"),error.get("code")
                    fields = []
                    if isinstance(code,str) and code in SAFE_ERROR_CODES:
                        fields.append(code)
                    if isinstance(param,str) and param in SAFE_ERROR_PARAMS:
                        fields.append(param)
                    if fields:
                        raise ValueError("模型接口 HTTP 400，服务端拒绝请求："+ " / ".join(fields))
        except (json.JSONDecodeError, UnicodeError, httpx.HTTPError):
            pass
    check_response(res.status_code)

async def models(m,key=None):
    ollama=m["protocol"]=="ollama"
    base=m["url"].removesuffix("/chat/completions").removesuffix("/models")
    if ollama:
        url=base.removesuffix("/api/chat").removesuffix("/api")+"/api/tags"
    else:
        url=base+"/models"
    async with httpx.AsyncClient(timeout=15,trust_env=False,verify=tls_context()) as client:
        res=await client.get(url,headers=headers_for(m,key))
    check_response(res.status_code)
    try:
        obj=res.json()
    except ValueError:
        raise ValueError("此服务未返回有效的模型列表，请手动填写模型 ID") from None
    rows=obj.get("models" if ollama else "data") if isinstance(obj,dict) else obj
    check(isinstance(rows,list),"此服务没有返回模型列表，请手动填写模型 ID")
    ids=set()
    for row in rows:
        name=row.get("name" if ollama else "id") if isinstance(row,dict) else row
        if isinstance(name,str) and 0<len(name.strip())<=180 and name.isprintable():
            ids.add(name.strip())
    check(ids,"列表为空，请检查密钥权限或手动填写模型 ID")
    return sorted(ids,key=str.casefold)


async def request(m, messages, maximum, key=None):
    ollama = m["protocol"]=="ollama"
    url=m["url"]
    if ollama:
        url += "/chat" if url.endswith("/api") else "/api/chat"
    elif not url.endswith("/chat/completions"):
        url += "/chat/completions"
    headers=headers_for(m,key)
    data = dict(model=m["model"],messages=messages,stream=m["stream"])
    if ollama:
        data["options"]={"num_predict":maximum}
    else:
        modern=m["protocol"] in ("closeai","openai") and m["model"].split("/")[-1].lower().startswith(("gpt-5","gpt-6","o1","o3","o4"))
        data["max_completion_tokens" if modern else "max_tokens"]=maximum
        if m["protocol"]=="deepseek":
            data["thinking"]={"type":"enabled" if m.get("thinking") else "disabled"}
        if m["stream"]:
            data["stream_options"]={"include_usage":True}
    text = ""
    usage = (None,None)
    async with httpx.AsyncClient(timeout=httpx.Timeout(90,connect=12),trust_env=False,verify=tls_context()) as client:
        async with client.stream("POST",url,json=data,headers=headers) as res:
            await check_completion_response(res)
            async def chunks():
                if not m["stream"]:
                    yield json.loads(await res.aread())
                    return
                async for line in res.aiter_lines():
                    if not line.strip() or line.startswith((":", "event:")):
                        continue
                    if not ollama and not line.startswith("data:"):
                        continue
                    part=line.removeprefix("data:").strip()
                    if part=="[DONE]":
                        return
                    yield json.loads(part)
            async for obj in chunks():
                if obj.get("error"):
                    raise ValueError("模型返回错误，请检查模型参数")
                if ollama:
                    text+=obj.get("message",{}).get("content") or ""
                    if obj.get("done"):
                        usage=(obj.get("prompt_eval_count"),obj.get("eval_count"))
                else:
                    if obj.get("usage"):
                        usage=(obj["usage"].get("prompt_tokens"),obj["usage"].get("completion_tokens"))
                    if obj.get("choices"):
                        choice=obj["choices"][0]
                        text+=(choice.get("delta") or choice.get("message") or {}).get("content") or ""
                check(len(text)<=100000,"回复过长")
    return text.strip(),usage


def decode(r, text):
    if r["stage"]=="judge" or nomination(r,r["queue"][0]):
        try:
            return json.loads(text[text.index("{"):text.rindex("}")+1])
        except (ValueError,TypeError):
            raise ValueError("模型未返回有效的行动 JSON") from None
    return {"text":text}


def rehearsal(r):
    i = r["queue"][0]
    stage = r["stage"]
    choices = nomination(r,i)
    if choices:
        return {"target":choices[(i+r["turn"])%len(choices)],"text":"根据当前座位顺序模拟选择。"}
    if stage=="judge":
        return dict(scores=[[31,25,15,8],[30,24,16,8]],refs=[[1,5,1,7],[2,6,2,8]],
                    text="演练评分。正方提出试点，反方关注长期投入，双方的外部数据仍待核实。")
    if stage in PAIRS:
        lines=[["我赞成。先用一周做小范围试点，观察实际效果。","我反对。短期试点看不到长期的人力成本。"],
               ["如果完全不做，如何衡量错失的收益？","试点之后由谁承担日常维护？"],
               ["安排固定轮值，并记录实际工时。","用现有方案的月度数据作为基线，先做成本估算。"],
               ["可逆试点能给我们决策所需的数据。","在明确投入上限之前，我仍主张维持现状。"]]
        return {"text":lines[PAIRS.index(stage)][i]}
    if stage=="summary":
        return {"text":"演练小结 · 大家都希望先验证效果。下一步可以比较试点与原方案的成本。"}
    if r["mode"]=="wolf":
        return {"text":f"我是 {i+1} 号。我想先听其他人的说法，再对照票型判断。"}
    lines=["先确定最想解决的问题，再讨论实现方式。","我会先做一周的小范围测试，看看有多少人愿意继续使用。",
           "这笔账还要算上维护成本。我们能给试点设一个预算上限吗？","建议同时记录放弃使用的原因，别只统计完成的人。",
           "我想补充一个条件，试点失败后能随时回到原方案。","可以先访谈三位目标用户，再投票决定。"]
    return {"text":lines[(i+r["turn"]-1)%len(lines)]}
