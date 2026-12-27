"""Normalize compatible HTTP responses without retaining raw bodies or private reasoning."""
import json
import re
import time
import httpx

MAX_CHARS = 100000
STOP = {"stop","end_turn","eos","completed","stop_sequence"}
LIMIT = {"length","max_tokens","max_output_tokens","max_completion_tokens"}
BLOCK = {"content_filter","safety","blocked","refusal"}
REASONS = STOP | LIMIT | BLOCK | {"tool_calls","function_call","error"}


def visible(raw):
    # Some local servers put their private scratchpad inside the content string.
    clean = re.sub(r"<(think|thinking|reasoning)>.*?(?:</\1>|$)", "", raw, flags=re.I|re.S)
    return clean.translate(dict.fromkeys(map(ord,"\u200b\u200c\u200d\ufeff"))).strip()


def content(value):
    if value is None:
        return ""
    if isinstance(value,str):
        return value
    if isinstance(value,list):
        return "".join(p["text"] for p in value if isinstance(p,dict) and
                       p.get("type","text") in ("text","output_text") and isinstance(p.get("text"),str))
    raise ValueError("模型正文格式异常")


async def frames(res,stream,ollama,diag):
    if not stream:
        yield json.loads(await res.aread())
        return
    # Accept SSE heartbeats, multiline data, and one-JSON-per-line compatible relays.
    pending=[]
    async for line in res.aiter_lines():
        line=line.strip().lstrip("\ufeff")
        if line.startswith((":", "event:", "id:", "retry:")):
            continue
        if line.startswith("data:"):
            line=line[5:].strip()
        if not line:
            if pending:
                raise ValueError("流式响应 JSON 不完整")
            continue
        if line=="[DONE]" and not ollama and not pending:
            diag["terminal"]=True
            return
        pending.append(line)
        try:
            obj=json.loads("\n".join(pending))
        except json.JSONDecodeError:
            if ollama or len(pending)>64:
                raise
            continue
        pending.clear()
        yield obj
    if pending:
        raise ValueError("流式响应 JSON 不完整")


async def read(res,stream,ollama,diag):
    received=time.monotonic()
    parts=[]
    size=0
    usage=(None,None)
    reason=None
    try:
        async for obj in frames(res,stream,ollama,diag):
            if not isinstance(obj,dict) or obj.get("error"):
                raise ValueError("模型返回错误，请检查模型参数")
            if ollama:
                msg=obj.get("message") or {}
                end=obj.get("done_reason")
                if obj.get("done"):
                    diag["terminal"]=True
                    usage=(obj.get("prompt_eval_count"),obj.get("eval_count"))
            else:
                if obj.get("usage"):
                    usage=(obj["usage"].get("prompt_tokens"),obj["usage"].get("completion_tokens"))
                choices=obj.get("choices") or []
                if not choices:
                    if reason in STOP and all(type(x) is int and x>=0 for x in usage):
                        break
                    continue
                choice=next((c for c in choices if c.get("index",0)==0),None)
                if not choice:
                    continue
                msg=choice.get("delta") or choice.get("message") or {}
                end=choice.get("finish_reason")
                if msg.get("refusal"):
                    end="refusal"
            if end:
                end=str(end).lower()
                if reason is None or reason in STOP:
                    reason=end if end in REASONS else "other"
                diag["finish"]=reason
            part=content(msg.get("content"))
            size+=len(part)
            if size>MAX_CHARS:
                raise ValueError("回复过长")
            if part and not parts:
                diag["content_ms"]=round((time.monotonic()-received)*1000)
            if part:
                parts.append(part)
            # A complete choice plus metering is final even if a relay keeps the socket open.
            if stream and (diag["terminal"] or
                           reason in STOP and all(type(x) is int and x>=0 for x in usage)):
                break
    except (json.JSONDecodeError,UnicodeError,TypeError,AttributeError,KeyError):
        raise ValueError("模型响应解析失败，请检查返回格式") from None
    except httpx.TransportError:
        diag["interrupted"]=True
        raise
    finally:
        text=visible("".join(parts))
        diag["chars"]=len(text)
        if all(type(n) is int and n>=0 for n in usage):
            diag["reported"]=usage
    if reason in LIMIT:
        raise ValueError("回复被截断，请提高输出上限或关闭思考模式")
    if reason in BLOCK:
        raise ValueError("模型拒答或内容被过滤")
    if reason and reason not in STOP:
        raise ValueError("模型未正常结束，请检查模型与对话接口")
    if stream and not diag["terminal"] and (ollama or not reason):
        diag["interrupted"]=True
        raise ValueError("流式响应中断，缺少结束标记")
    if not text:
        raise ValueError("模型无正文，请检查模型、输出上限或思考设置")
    if re.search(r"</?(?:think|thinking|reasoning)>",text,re.I):
        raise ValueError("推理内容边界异常")
    return text,usage
