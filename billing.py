"""Single-match metering. Freeze the price and manual exchange rate at dispatch."""
from datetime import datetime, timezone
import json
from decimal import Decimal

MILLION = 1_000_000


def price(model):
    return dict(currency=model.get("currency","CNY"), fx=model.get("cny_per_usd"),
                input=model.get("input_price"), output=model.get("output_price"))


def convert(amount, rate):
    if rate["currency"] == "CNY":
        return amount, float(Decimal(str(amount)) / Decimal(str(rate["fx"]))) if rate["fx"] else None
    return (float(Decimal(str(amount)) * Decimal(str(rate["fx"]))) if rate["fx"] else None), amount


def amount(rate, tokens):
    if rate["input"] is None or rate["output"] is None:
        return None
    return float((tokens[0]*Decimal(str(rate["input"]))+tokens[1]*Decimal(str(rate["output"])))/MILLION)


def prepare(room, entry, model, messages):
    if not model:
        return ""
    rate = price(model)
    # Conservative estimate, not a tokenizer or provider-side hard spending limit.
    size = len(json.dumps(messages,ensure_ascii=False).encode("utf-8"))
    entry.update(price=rate, requested_at=datetime.now(timezone.utc).isoformat(),
                 provider=model["protocol"], model_id=model["model"], prompt_bytes=size)
    total = amount(rate,(size,room["output"]))
    reserve = None if total is None else convert(total, rate)[0]
    if room["budget"]:
        if reserve is None:
            return "本次无法估价，请核对模型单价和美元汇率"
        if reserve + room["cost"] > room["budget"]:
            return f"本步估算需预留 ¥{reserve:.6f}，超出本局剩余额度，未发送请求"
    if reserve is not None:
        entry["reserve"]=reserve
    return ""


def settle(room, entry, usage):
    if "usage" in entry:
        return
    if not all(type(x) is int and x>=0 for x in usage):
        room["unknown"]=True
        return
    entry["usage"]=usage
    room["tokens"]+=sum(usage)
    rate=entry["price"]
    total=amount(rate, usage)
    if total is None:
        room["unknown"]=True
        return
    cny,usd=convert(total,rate)
    if usd is not None:
        entry["usd"]=usd
    if cny is None:
        room["unknown"]=True
    else:
        room["cost"]=float(Decimal(str(room["cost"]))+Decimal(str(cny)))
        entry["cost"]=cny
        entry.pop("reserve",None)


def summary(room):
    records=room["records"]
    usd=sum(item.get("usd",0) for item in records)
    complete=not room["unknown"] and all("usd" in item or item.get("model")=="demo" for item in records)
    return dict(usd=usd if complete else None, held=sum(item.get("reserve",0) for item in records),
                unknown_usd=sum(item["usd"] for item in records if "usd" in item and "cost" not in item))
