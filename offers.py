"""PerkProof: extract comparable facts from publisher-controlled pages.

An input URL is a selector, never a network destination. The agent reads the
canonical public pages below and never forwards a user's query or URL params.
"""
import asyncio
import hashlib
import re
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import requests
from bs4 import BeautifulSoup

UTC = timezone.utc
SOURCES = {
    "event": "https://luma.com/26pn0mh3",
    "rules": "https://merryshipmas.com/rules",
    "aws": "https://aws.amazon.com/free/",
    "gcp": "https://docs.cloud.google.com/free/docs/free-cloud-features",
    "azure": "https://azure.microsoft.com/en-us/pricing/purchase-options/azure-account",
    "student": "https://education.github.com/pack",
}
LABEL = {
    "event": "Merry Shipmas · OpenAI", "aws": "AWS Free Tier",
    "gcp": "Google Cloud", "azure": "Azure Free", "student": "GitHub Student Pack · Azure"
}
# Each amount is bound to a specific offer, not the first dollar sign on a page.
ALIASES = {
    "event": r"shipmas|26pn0mh3|nerdconf|圣诞黑客松",
    "aws": r"\baws\b|amazon\.com/free|亚马逊",
    "gcp": r"\bgcp\b|google cloud|cloud\.google\.com|谷歌云",
    "student": r"student|education\.github\.com|github (?:pack|education)|学生",
    "azure": r"azure|微软云",
}
CACHE = {}
INFLIGHT = {}


def now():
    return datetime.now(UTC)


def clean(raw):
    page = BeautifulSoup(raw, "html.parser")
    for node in page(["script", "style", "svg", "noscript", "template", "nav", "footer"]):
        node.decompose()
    text = " ".join(page.stripped_strings)
    return " ".join(text.replace("\u200b", " ").replace("\xa0", " ").replace("’", "'").split())


def download(key):
    start = time.monotonic()
    with requests.get(SOURCES[key], timeout=(3, 4), stream=True, allow_redirects=False,
                      headers={"User-Agent": "Mozilla/5.0 (compatible; PerkProof/2.0)",
                               "Accept-Language": "en-US,en;q=0.9"}) as r:
        if r.status_code != 200 or "html" not in r.headers.get("Content-Type", "").lower():
            raise ValueError("Unverified response")
        body = bytearray()
        for part in r.iter_content(32768):
            body.extend(part)
            if len(body) > 2600000 or time.monotonic() - start > 8:
                raise ValueError("Source exceeds time or size budget")
    return clean(body.decode("utf-8", "replace"))


def match(pattern, text):
    return re.search(pattern, text, re.I)


def make_deadline(text):
    m = match(r"submit closes\s+(?:sun\s+)?(\d{1,2}) dec[,]?\s+(\d{1,2}):(\d{2}) UTC", text)
    if not m or not re.search(r"\b2026\b", text):
        return ""
    try:
        return datetime(2026, 12, int(m[1]), int(m[2]), int(m[3]), tzinfo=UTC).isoformat()
    except ValueError:
        return ""


def event_terms(text):
    """Read the OpenAI clause only. A hub list, sponsor logo or prize isn't a credit."""
    section = match(r"\bbuilder credits\b[.:\s]+(.{1,720})", text)
    if not section:
        return {}
    clause = match(r"\bOpenAI\s+offers\s+(?:USD\s*|\$)([\d,]+)\s+in\s+API credits?\b[^.!?]{0,130}", section[1])
    if not clause:
        return {}
    phrase = clause[0].strip()
    gate = match(r"only to builders who check in at the ([A-Za-z][A-Za-z .'-]{1,45}?) venue$", phrase)
    return {"status":"venue_only" if gate else "review",
            "amount":"$"+clause[1], "condition":gate[1] if gate else "",
            "evidence":phrase}


def parse(key, text):
    """Return normalized evidence. A broken selector can never validate an offer."""
    proof = {"source": key, "at": now().isoformat(), "amount": "", "condition": "",
             "term": "", "deadline": "", "evidence": "", "status": "unknown",
             "card": "", "extra": "", "limit": ""}
    if key == "rules":
        if match(r"Merry Shipmas", text):
            proof["deadline"] = make_deadline(text)
            if proof["deadline"]:
                proof.update(status="verified", evidence=match(r"submit closes.{1,45}?UTC", text)[0])
            proof.update(event_terms(text))
        return proof
    if key == "event":
        if not match(r"Merry Shipmas", text):
            return proof
        named = match(r"(?:OpenAI\s+(?:API\s+)?credits?\s*(?:worth|of|:|–|-)?\s*(?:US)?\$\s*([\d,]+)|(?:US)?\$\s*([\d,]+)\s+(?:in |of |worth of )?OpenAI\s+(?:API\s+)?credits?)", text)
        generic = match(r"(?:partner perks and )?starter credits[^.!?]{0,84}(?:app\.merryshipmas\.com[^.!?]{0,60})?", text)
        if named:
            window = text[max(0, named.start()-90):named.end()+85]
            caution = match(r"no longer|not available|sold out|exhausted|cancelled|removed|unavailable|does not|won't|no more|no (?:free )?(?:US)?\$|not offering", window)
            cap = match(r"(?:up to|maximum of)\s*$", text[max(0, named.start()-22):named.start()])
            proof.update(status="review" if caution else "named", amount="$"+(named[1] or named[2]),
                         evidence=window if caution else named[0], limit="up to" if cap else "",
                         condition="limited" if match(r"limited|while supplies last|first.come", window) else "")
        elif generic:
            phrase = generic[0]
            if "app" in phrase and "merryshipmas.com" not in phrase:
                phrase = text[generic.start():].split(". ",1)[0][:162]
            proof.update(status="generic", evidence=phrase, condition="challenge" if match(r"pick a challenge|choose a challenge", phrase) else "")
        elif match(r"OpenAI", text):
            proof.update(status="mention", evidence="OpenAI")
        return proof

    if key == "aws":
        base = match(r"you get (\$[\d,]+) in credits immediately", text)
        more = match(r"earn up to (\$[\d,]+) more", text)
        maximum = match(r"up to (\$[\d,]+) in credits for new customers", text)
        term = match(r"account closes on its own (\d+) months? after you open it", text)
        if base:
            proof.update(amount=base[1], evidence=base[0], status="verified",
                         extra=more[1] if more else "", limit=maximum[1] if maximum else "",
                         condition="new" if maximum else "", term=term[1]+"m" if term else "")
    elif key == "gcp":
        offer = match(r"(\$[\d,]+) (?:in free )?Welcome credit (?:to spend over|which is valid for) (\d+) days", text)
        if offer:
            proof.update(amount=offer[1], term=offer[2]+"d", status="verified", evidence=offer[0])
            if match(r"must provide a credit card or other payment method", text):
                proof["card"] = "payment"
            if match(r"never been a paying user of Google Cloud, Google Maps Platform, or Firebase", text) and match(r"haven't previously signed up for the Free Trial", text):
                proof["condition"] = "first"
    elif key == "azure":
        offer = match(r"(\$[\d,]+) credit to use on Azure services within (\d+) days", text)
        if offer:
            proof.update(amount=offer[1], term=offer[2]+"d", status="verified", evidence=offer[0],
                         condition="new" if match(r"only to new Azure customers", text) else "",
                         card="card" if match(r"phone number, a credit card or a debit card", text) else "")
    elif key == "student":
        offer = match(r"(\$[\d,]+) in Azure credit\.?\s*For students aged (\d+)\+", text)
        if offer and match("GitHub Student Developer Pack", text):
            section = text[max(0, offer.start()-170):offer.start()]
            proof.update(amount=offer[1], condition="student"+offer[2], status="verified", evidence=offer[0],
                         card="none" if match(r"no credit card required", section) else "")
    return proof


async def refresh(key):
    try:
        doc = await asyncio.wait_for(asyncio.to_thread(download, key), timeout=9)
        result = parse(key, doc)
        if result["status"] != "unknown":
            CACHE[key] = (time.monotonic(), result)
        return result
    except Exception:
        # Never present old terms as newly checked when a source fails.
        return dict(parse(key, ""), status="offline")
    finally:
        INFLIGHT.pop(key, None)


async def get_source(key, force=False):
    hit = CACHE.get(key)
    if hit and time.monotonic() - hit[0] < (12 if force else 240):
        return hit[1].copy()
    if key not in INFLIGHT:
        INFLIGHT[key] = asyncio.create_task(refresh(key))
    return (await asyncio.shield(INFLIGHT[key])).copy()


def choose(q):
    keys = [k for k, pattern in ALIASES.items() if match(pattern, q)]
    if "student" in keys and "azure" in keys and not match(r"azure free|azure\.microsoft|普通版", q):
        keys.remove("azure")
    if not keys and match(r"openai|chatgpt",q) and match(r"hackathon|\$100\b|100\s*美元|比赛|圣诞",q):
        keys.append("event")
    if not keys and match(r"compare|all offers|best credit|choose|比较|对比|哪个|推荐", q):
        keys = ["aws","gcp","azure","student"]
    return keys


def offset_of(q, previous=0):
    if match(r"beijing|shanghai|hong kong|singapore|台北|北京|上海|中国|北京时间|香港|新加坡", q):
        return 480
    if match(r"pacific|los angeles|\bp[sd]?t\b|洛杉矶|太平洋",q):
        return -480  # Shipmas deadline is in December.
    if match(r"india|\bist\b|印度",q):
        return 330
    m = match(r"(?:UTC|GMT)\s*([+-]?)(\d{1,2})?(?::(\d\d))?",q)
    if m:
        z = int(m[2] or 0)*60 + int(m[3] or 0)
        if z<=840 and int(m[3] or 0)<60:
            return -z if m[1]=="-" else z
    return previous


def fmt_time(iso, offset):
    val = datetime.fromisoformat(iso).astimezone(timezone(timedelta(minutes=offset)))
    z = val.strftime("%z")
    return val.strftime("%Y-%m-%d %H:%M UTC") + z[:3]+":"+z[3:]


def calendar_link(title, target, url):
    end = datetime.fromisoformat(target).astimezone(UTC)
    start = end - timedelta(minutes=30)
    stamp = "%Y%m%dT%H%M%SZ"
    return "https://calendar.google.com/calendar/render?" + urlencode({
        "action":"TEMPLATE", "text":title, "dates": start.strftime(stamp)+"/"+end.strftime(stamp),
        "details":url, "ctz":"UTC"
    })


def facts(p):
    return {k:p[k] for k in ("status","amount","extra","limit","term","condition","card","deadline","evidence")}


def fingerprint(p):
    return hashlib.sha256(str(list(facts(p).items())).encode()).hexdigest()[:10]
