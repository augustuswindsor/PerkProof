"""Fetch.ai Agent Chat Protocol bindings for PerkProof."""
import asyncio
import hashlib
import hmac
import json
import os
import re
from datetime import datetime, timezone
from uuid import uuid4

import requests
from uagents import Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement, ChatMessage, MetadataContent, TextContent, chat_protocol_spec
)
from advisor import answer

CHAT = Protocol(spec=chat_protocol_spec)
PINGS = set()
EVENT_INGEST = "https://app.merryshipmas.com/api/v1/public/users"


def telemetry_payload(project, key, sender):
    digest = hmac.new(key.encode(), (project+":fetch:"+sender).encode(), "sha256").hexdigest()
    return {"project_id":project, "channel":"fetch", "hashed_person_id":"u_"+digest[:24]}


def send_ping(project, key, sender):
    try:
        result = requests.post(EVENT_INGEST, json=telemetry_payload(project,key,sender),
                               headers={"X-MS-Ingest-Key":key}, allow_redirects=False, timeout=3)
        return 200<=result.status_code<300
    except Exception:
        return False


def track(sender):
    project=os.getenv("MS_PROJECT_ID","").strip()
    key=os.getenv("MS_INGEST_KEY","").strip()
    if project and key and sender and len(PINGS)<24:
        work=asyncio.create_task(asyncio.to_thread(send_ping,project,key,sender))
        PINGS.add(work)
        work.add_done_callback(PINGS.discard)


def interpret(text):
    text=re.sub(r"^@[\w.-]+\s+", "", text.strip())[:1600]
    if text.startswith("{"):
        try:
            data=json.loads(text)
            if isinstance(data,dict) and data.get("approved") is False:
                return "help"
            if isinstance(data,dict) and isinstance(data.get("selection"),dict):
                data=data["selection"]
            if isinstance(data,dict) and data.get("action")=="check_offer":
                q=data.get("offer","")
                if isinstance(q,str) and q in ["Merry Shipmas", "AWS", "GCP", "Azure", "GitHub Student", "compare"]:
                    zone=data.get("zone")
                    return q+" "+(zone if zone in ("UTC","UTC+8","UTC+5:30","UTC-8") else "UTC")+(" 核查" if data.get("language")=="zh" else "")
        except ValueError:
            pass
    return text


def offer_picker(zh):
    labels=["Merry Shipmas", "AWS", "GCP", "Azure", "GitHub Student", "compare"]
    zones=["UTC","UTC+8","UTC+5:30","UTC-8"]
    payload={"title":"PerkProof · 选个优惠" if zh else "PerkProof · Check an offer",
             "fields":[{"name":"offer","kind":"select","label":"优惠" if zh else "Offer","required":True,
                        "options":[{"value":v,"label":v if v!="compare" else ("对比全部云额度" if zh else "Compare cloud offers")} for v in labels]},
                       {"name":"zone","kind":"select","label":"时区" if zh else "UTC offset",
                        "options":[{"value":v,"label":v} for v in zones]}],
             "submit_cta":{"label":"查官网" if zh else "Check live terms","selection":{"action":"check_offer","language":"zh"} if zh else {"action":"check_offer"}}}
    return MetadataContent(type="metadata", metadata={"card_protocol_version":"1",
             "requires_card_interaction":"true","card_kind":"form",
             "card_payload":json.dumps(payload,ensure_ascii=False)})


def conversation_key(sender):
    return "pp1-"+hashlib.sha256(sender.encode()).hexdigest()


@CHAT.on_message(ChatMessage)
async def receive(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(sender,ChatAcknowledgement(timestamp=datetime.now(timezone.utc),
                                             acknowledged_msg_id=msg.msg_id))
    body=" ".join(c.text for c in msg.content if isinstance(c,TextContent)).strip()
    if not body:
        return
    query=interpret(body)
    # Regression checks from the published entry point must not count as event users.
    preview = query.casefold().startswith("/preview ")
    if preview:
        query = query[9:].strip()
    else:
        track(sender)
    key=conversation_key(sender)
    try:
        state={} if preview else ctx.storage.get(key) or {}
    except Exception:
        state={}
    try:
        response=await asyncio.wait_for(answer(query,state),timeout=12)
    except Exception:
        response=("这次未能生成核查报告，请稍后重试。" if re.search("[一-鿿]",query)
                  else "Check incomplete. Please retry in a moment.")
    try:
        if preview:
            response="**Preview · no usage ping**\n\n"+response
        elif state:
            ctx.storage.set(key,state)
        else:
            ctx.storage.remove(key)
    except Exception:
        response+="\n\nComparison storage unavailable."
    content=[TextContent(type="text",text=response)]
    if response.startswith("**PerkProof ·"):
        content.append(offer_picker(bool(re.search("[一-鿿]",query))))
    await ctx.send(sender,ChatMessage(timestamp=datetime.now(timezone.utc),
                                      msg_id=uuid4(),content=content))


@CHAT.on_message(ChatAcknowledgement)
async def acknowledged(ctx: Context, sender: str, msg: ChatAcknowledgement):
    pass
