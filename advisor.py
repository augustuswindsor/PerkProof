"""Render evidence, exact differences and opt-in calendar actions in chat."""
import asyncio
import re
from datetime import datetime, timedelta, timezone

from offers import (SOURCES, LABEL, choose, facts, fingerprint, fmt_time, get_source,
                    calendar_link, match, now, offset_of)


def difference(p, before, zh):
    if not before:
        return ""
    fields = {"status":"来源状态","amount":"基础金额","extra":"附加额度","limit":"上限",
              "term":"时长","condition":"条件","card":"付款要求","deadline":"提交截止","evidence":"原文"}
    changed = [k for k in fields if p[k]!=before.get(k)]
    if not changed:
        return "和上次核查相同。" if zh else "Unchanged since your last check."
    if len(changed)>1 and "evidence" in changed:
        changed.remove("evidence")
    description = []
    for k in changed:
        a, b = before.get(k) or "—", p[k] or "—"
        description.append(f"{fields[k] if zh else k} {a} → {b}")
    return ("发现变化 · " if zh else "Changed · ") + " / ".join(description)


def time_label(term, zh):
    if not term:
        return ""
    unit = (" 天" if term[-1]=="d" else " 个月") if zh else (" days" if term[-1]=="d" else " months")
    return term[:-1]+unit


def summary(p, zh, asked):
    def tr(a,b):
        return a if zh else b
    key, state, amount = p["source"],p["status"],p["amount"]
    if state=="offline":
        return tr("来源暂时无法读取。保留了上一次结果，请稍后重查。","Source unreachable. Previous evidence kept. Try again soon.")
    if state=="unknown":
        return tr("网页内容不足，无法核实金额。请查看下方官方页面。","No reliable match on the live page. Check the source below.")
    if key=="event":
        claim = asked or "$100"
        if state=="venue_only":
            venue=p["condition"]
            city="旧金山" if venue.casefold()=="san francisco" else venue
            return tr(f"仅线上参赛不符合条件。{amount} 的 OpenAI API 额度要求在{city}会场签到。选赛道或交作品都不能代替签到。",
                      f"Online-only builders are ineligible. The {amount} OpenAI API credit requires check-in at the {venue} venue. Picking a challenge or submitting a project does not qualify on its own.")
        if state=="rule_review":
            return tr("主办方列出了 OpenAI 额度。请核对下方资格条款，暂不能确认线上参与者可领。",
                      "The rules mention OpenAI credits. Check the eligibility clause below before assuming online access.")
        if state=="review":
            return tr("页面出现限制或撤销字样，需要人工查看上下文。","The offer has a possible restriction or withdrawal. Review the exact wording.")
        if state=="named":
            cap=tr("最高 ","Up to ") if p["limit"] else ""
            limited=tr("名额有限。","Limited availability. ") if p["condition"] else ""
            return tr(f"页面列出{cap}{amount} 的 OpenAI 额度。{limited}个人到账须另查。",f"{cap}{amount} OpenAI credit listed. {limited}Account receipt is separate.")
        if state=="generic":
            action=tr("选赛道后进参赛后台查看。","Check the event app after choosing a challenge.") if p["condition"] else tr("请核对活动后台。","Check the event app.")
            return tr(f"未核实 {claim}。报名页只写了启动额度，没有明确 OpenAI 金额或发放日。", f"{claim} unconfirmed. The listing mentions starter credits without an OpenAI amount or payout date.")+" "+action
        return tr("网页提到了 OpenAI，没有找到对应的额度条款。","OpenAI is mentioned. No matching credit terms found.")
    line = amount
    if key=="aws":
        line += tr(" 开户可得"," upfront")
        if p["extra"]:
            line += tr("，用指定服务再赚最高 "," + earn up to ")+p["extra"]+tr(""," through service activities")
        if p["limit"]:
            line += tr("，总上限 "," · total cap ")+p["limit"]
    if p["term"]:
        line += " · "+time_label(p["term"],zh)
        if key=="aws":
            line += tr("或用尽即止"," or until credits run out")
    if asked and asked not in (amount,p["limit"]):
        line += tr(f" · 不支持 {asked} 的说法",f" · {asked} claim unsupported")
    cond = p["condition"]
    if cond=="new":
        line+=tr(" · 仅限新客户"," · new customers")
    if cond=="first":
        line+=tr(" · 未参加过试用且未付费使用 Google Cloud、Maps Platform 或 Firebase"," · no previous trial or paid Google Cloud, Maps Platform or Firebase use")
    if cond.startswith("student"):
        line+=tr(" · 需学生认证，"," · verified student, ")+cond[7:]+"+"
    if p["card"]=="none":
        line+=tr(" · 无需信用卡"," · no credit card required")
    elif p["card"]=="card":
        line+=tr(" · 需电话及银行卡验证"," · phone and card required")
    elif p["card"]=="payment":
        line+=tr(" · 需有效付款方式"," · payment method required")
    return line


def start_date(q, off):
    m=match(r"\b(20\d\d-\d\d-\d\d)(?:[ T](\d\d?):(\d\d))?",q)
    if not m:
        return None
    try:
        d=datetime.fromisoformat(m[1]).replace(hour=int(m[2] or 0),minute=int(m[3] or 0))
        return d.replace(tzinfo=timezone(timedelta(minutes=off)))
    except ValueError:
        return None


def calendar(p, q, off, zh, at):
    key=p["source"]
    when=p["deadline"]
    if key=="event":
        if not when:
            return "未核实作品截止时间。" if zh else "Project deadline unavailable."
        label="作品提交截止（与发放时间无关）" if zh else "Project submission cutoff · separate from credit timing"
        title="Merry Shipmas · Submit project"
        url=SOURCES["rules"]
    elif p["term"].endswith("d"):
        date=start_date(q,off)
        if not date:
            return ""
        # Use a conservative reminder, not an inferred billing expiry instant.
        when=(date+timedelta(days=int(p["term"][:-1])-1)).isoformat()
        label="按所填开通时间估算，提前一天检查余额" if zh else "Estimated early review · one day before trial length elapses"
        title=LABEL[key]+" · Review trial balance"
        url=SOURCES[key]
    else:
        return ""
    label+=" · "+fmt_time(when,off)
    if datetime.fromisoformat(when)<=at:
        return label + ("（已过）" if zh else " (passed)")
    link=calendar_link(title,when,url)
    return label + "\n[" + ("预填日历，确认后保存" if zh else "Open calendar draft") + "]("+link+")"


def help_text(zh):
    if zh:
        return ("**PerkProof · 额度核查**\n\n试试「Merry Shipmas 真送 $100 吗？北京时间」"
                "或「比较 AWS 和 Google Cloud」。也支持 Azure、GitHub 学生包和这些活动的官方链接。"
                "\n\n输入「复查」比较上次结果，输入「清除记录」删除本次会话记录。"
                "输入「Google Cloud 开通于 2026-12-12 09:30 UTC+8」可生成余额检查日历。")
    return ("**PerkProof · developer credits**\n\nTry **Is Merry Shipmas giving everyone $100? UTC+8**"
            " or **Compare AWS and Google Cloud**. Also supports Azure, GitHub Student Pack and their official offer links."
            "\n\nUse **recheck** for a change report, **forget** to clear your saved comparison, or "
            "**Google Cloud started 2026-12-12 09:30 UTC+8** for an early review calendar.")


async def answer(query, state, fetch=get_source, at=None):
    """State is private to one sender. Do not retain question text or arbitrary links."""
    q=query.strip()[:1600]
    zh=bool(re.search(r"[\u3400-\u9fff]",q))
    tr=lambda a,b: a if zh else b
    if match(r"^(forget|reset|清除记录|忘记|重置)[.!。 ]*$",q):
        state.clear()
        return tr("已清除比较记录。","Cleared your comparison history.")
    keys=choose(q)
    repeat=bool(match(r"recheck|refresh|compare again|what changed|check again|changes?\??$|复查|再查|有变|更新|变动",q))
    if not keys and (repeat or match(r"deadline|calendar|remind|again|changed|when|online|eligible|线上|资格|截止|提醒|日历|时间|20\d\d-\d\d-\d\d",q)) and "://" not in q:
        keys=state.get("last",[])
    if not keys:
        return help_text(zh)
    off=offset_of(q,state.get("offset",0))
    at=at or now()
    request=list(keys)+(["rules"] if "event" in keys else [])
    values=await asyncio.gather(*(fetch(k,repeat) for k in request))
    found=dict(zip(request,values))
    claim=match(r"(?:\$|USD\s*)(\d[\d,]*)|(\d[\d,]*)\s*(?:美元|USD)",q)
    asked="$"+(claim[1] or claim[2]) if claim and len(keys)==1 else ""
    summaries=[]
    history=state.setdefault("history",{})
    checked=[]
    same_event="event" in keys and all(history.get(k)==facts(found[k]) for k in ("rules","event"))
    for key in keys:
        p=found[key].copy()
        cited=key
        if key=="event" and found["rules"]["status"] in ("venue_only","review"):
            # Use the eligibility source even if the listing has older or broader wording.
            p.update(facts(found["rules"]))
            if p["status"]=="review":
                p["status"]="rule_review"
            cited="rules"
        if key=="event" and p["status"]=="generic" and not asked:
            asked="$100"
        label=LABEL[key]
        lines=[f"**{label}**",summary(p,zh,asked)]
        if key=="event" and found["rules"]["status"] in ("unknown","offline"):
            lines.append(tr("本次未能核实主办方资格规则。","Could not verify the official eligibility rules on this check."))
        for source in ([key,"rules"] if key=="event" else [key]):
            proof=found[source]
            if proof["status"] not in ("offline","unknown"):
                if proof["at"] not in checked:
                    checked.append(proof["at"])
                prev=history.get(source)
                diff=difference(proof,prev,zh)
                if diff and facts(proof)!=prev:
                    origin=tr("规则","Rules") if source=="rules" else ("Luma" if source=="event" else "")
                    lines.append((origin+" · " if origin else "")+diff)
                elif repeat and source==cited and diff and key!="event":
                    lines.append(diff)
                history[source]=facts(proof)
            if source==cited and proof["evidence"]:
                safe=re.sub(r"[\[\]<>*_~\\]", "",proof["evidence"])[:180]
                lines.append("“"+safe+"”")
        if key=="event" and repeat and all(found[k]["status"] not in ("unknown","offline") for k in ("rules","event")):
            if same_event:
                lines.append(tr("和上次核查相同。","Unchanged since your last check."))
        names={"event":"Luma","aws":"AWS","azure":"Microsoft","student":"GitHub Education","gcp":"Google Cloud"}
        ref=f"[{names[key]}]({SOURCES[key]})"
        if key=="event":
            ref=f"[Builder Rules]({SOURCES['rules']}#claiming-a-prize) · {ref}"
            if cited!="rules":
                ref+=" · [Dashboard](https://app.merryshipmas.com/ms/build)"
            p["deadline"]=found["rules"]["deadline"]
        if p["status"] not in ("offline","unknown"):
            ref+=" · #"+fingerprint(p)
        lines.append(ref)
        plan=calendar(p,q,off,zh,at)
        if plan:
            lines.append(plan)
        elif p["term"].endswith("d") and not start_date(q,off) and len(keys)==1:
            lines.append(tr("附开通日期 YYYY-MM-DD 和时区即可生成检查日历。","Add your start date YYYY-MM-DD and time zone for a review calendar."))
        summaries.append("  \n".join(lines))
    state.update(last=keys,offset=off)
    prefix=""
    if len(keys)>1:
        if match(r"no (?:credit )?card|without (?:a )?(?:credit )?card|没卡|免卡|无需信用卡|不绑卡",q):
            candidates=[LABEL[k] for k in keys if found[k]["card"]=="none"]
            prefix=tr("明确免信用卡的选项","Explicitly card-free") + " · "+(", ".join(candidates) or tr("未核实","none verified"))
        else:
            eligible=[k for k in keys if found[k]["status"]=="verified" and found[k]["amount"]]
            if eligible:
                best=max(eligible,key=lambda k:int(found[k]["amount"][1:].replace(",","")))
                prefix=tr("已核实的最高基础金额","Largest verified base amount")+" · "+LABEL[best]+" "+found[best]["amount"]
    if checked:
        stamp=fmt_time(min(checked),off)
        summaries.append(tr("采集时间（最早）","Oldest check")+" · "+stamp+" · "+tr("发送「复查」可对比变化。","Send **recheck** to compare."))
    return "\n\n".join(([prefix] if prefix else [])+summaries)
