"""Offline regression suite. Provider wording below is synthetic test data."""
import asyncio
import json
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch, AsyncMock
from uuid import uuid4

from uagents_core.contrib.protocols.chat import (ChatMessage, ChatAcknowledgement,
                                                StartSessionContent, TextContent)
from offers import clean, parse, choose, offset_of, facts, fmt_time, SOURCES
from advisor import answer
from protocol import receive, interpret, offer_picker, telemetry_payload, CHAT

AT=datetime(2026,12,12,14,tzinfo=timezone.utc)
EVENT="Merry Shipmas. Community Cup $100. Partner perks and starter credits unlock inside app.merryshipmas.com once you pick a challenge. Sponsor OpenAI."
RULES="Merry Shipmas 2026. Submit closes Sun 20 Dec 07:59 UTC."
VENUE=" Builder credits. OpenAI offers USD 100 in API credits only to builders who check in at the San Francisco venue."
DATA={"event":EVENT,"rules":RULES,
      "aws":"Up to $200 in credits for new customers. You get $100 in credits immediately. Earn up to $100 more. The account closes on its own 6 months after you open it.",
      "gcp":"$300 Welcome credit to spend over 90 days. You must provide a credit card or other payment method.",
      "azure":"$200 credit to use on Azure services within 30 days. Available only to new Azure customers. Phone number, a credit card or a debit card",
      "student":"GitHub Student Developer Pack. No credit card required. $100 in Azure credit. For students aged 18+."}


class Facts(unittest.TestCase):
    def test_venue_requires_explicit_checkin(self):
        self.assertEqual(parse("rules",RULES+" Hubs include San Francisco. OpenAI sponsor. Prize USD 100.")["condition"],"")
        changed=parse("rules",RULES+VENUE.replace("San Francisco","London").replace("100","125"))
        self.assertEqual((changed["status"],changed["condition"],changed["amount"]),("venue_only","London","$125"))
        no_gate=parse("rules",RULES+VENUE.replace("only to builders","to builders"))
        self.assertEqual(no_gate["status"],"review")
    def test_disjoint_prize_and_sponsor(self):
        proof=parse("event",EVENT)
        self.assertEqual(proof["status"],"generic")
        self.assertEqual(proof["amount"],"")
        self.assertEqual(proof["condition"],"challenge")
    def test_unannounced(self):
        self.assertEqual(parse("event","Merry Shipmas · OpenAI")["status"],"mention")
    def test_limit(self):
        p=parse("event","Merry Shipmas. Limited pool of up to $100 in OpenAI API credits.")
        self.assertEqual((p["limit"],p["condition"]),("up to","limited"))
    def test_withdrawal(self):
        p=parse("event","Merry Shipmas. $100 in OpenAI credits are no longer available.")
        self.assertEqual(p["status"],"review")
    def test_block(self):
        self.assertEqual(parse("event","Check your browser $100 in OpenAI credits")["status"],"unknown")
    def test_hide_script_and_footers(self):
        self.assertEqual(clean("<script>$100</script><p>Offer</p><footer>$200</footer>"),"Offer")
    def test_deadline(self):
        dt=parse("rules",RULES)["deadline"]
        self.assertIn("12-20 15:59",fmt_time(dt,offset_of("北京时间")))
        self.assertIn("12-19 23:59",fmt_time(dt,offset_of("Pacific")))
        self.assertIn("13:29",fmt_time(dt,offset_of("UTC+5:30")))
        self.assertFalse(parse("rules",RULES.replace("20 Dec","32 Dec"))["deadline"])
    def test_isolated_user_identifier(self):
        a=telemetry_payload("project","test-secret","person")
        self.assertEqual(set(a),{"project_id","channel","hashed_person_id"})
        self.assertRegex(a["hashed_person_id"],r"^u_[a-f0-9]{24}$")
        self.assertNotEqual(a,telemetry_payload("project","test-secret","other"))
        self.assertNotEqual(a,telemetry_payload("project","other","person"))
    def test_selection(self):
        self.assertEqual(choose("https://education.github.com/pack Azure"),["student"])
        self.assertEqual(choose("https://example.org/free"),[])
        self.assertEqual(choose("Check OpenAI docs"),[])
        self.assertEqual(choose("AWS vs Google Cloud"),["aws","gcp"])
    def test_card(self):
        for zh in (False,True):
            m=offer_picker(zh).metadata
            self.assertEqual(m["card_kind"],"form")
            self.assertEqual(json.loads(m["card_payload"])["fields"][0]["name"],"offer")
        self.assertEqual(interpret('{"action":"check_offer","offer":"AWS","zone":"UTC+8"}'),"AWS UTC+8")
        self.assertEqual(interpret("@PerkProof Merry Shipmas"),"Merry Shipmas")
    def test_official_playground_result(self):
        response={"selection":{"offer":"Merry Shipmas","zone":"UTC+8","action":"check_offer"},"approved":True}
        self.assertEqual(interpret(json.dumps(response)),"Merry Shipmas UTC+8")
        response["selection"]["language"]="zh"
        self.assertIn("核查",interpret(json.dumps(response)))
        response["approved"]=False
        self.assertEqual(interpret(json.dumps(response)),"help")


class Workflow(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.state={}
        self.data=DATA.copy()
        self.calls=[]
    async def fetch(self,k,refresh):
        self.calls.append((k,refresh))
        return parse(k,self.data[k])
    async def ask(self,q):
        return await answer(q,self.state,self.fetch,AT)
    async def test_rules_win_over_listing(self):
        self.data["event"]="Merry Shipmas. Everyone gets $100 in OpenAI API credits."
        self.data["rules"]=RULES+VENUE+" For Luxor, get USD 250."
        r=await self.ask("Is Merry Shipmas giving everyone $100? UTC+8")
        self.assertIn("Online-only builders are ineligible",r)
        self.assertIn("$100 OpenAI API",r)
        self.assertIn("San Francisco venue",r)
        self.assertIn("rules#claiming-a-prize",r)
        self.assertIn("15:59 UTC+08:00",r)
        self.assertNotIn("Luxor",r)
        self.assertNotIn("Everyone gets",r)
        self.assertIn("旧金山",await self.ask("只在线上参加呢？"))
    async def test_rule_change_and_source_loss(self):
        await self.ask("Shipmas")
        self.data["rules"]+=VENUE
        out=await self.ask("recheck")
        self.assertIn("Rules · Changed",out)
        self.assertNotIn("Unchanged",out)
        self.assertIn("Unchanged",await self.ask("recheck"))
        self.data["event"]="missing listing"
        self.assertIn("San Francisco",await self.ask("recheck"))
        self.data["rules"]="missing rules"
        self.assertNotIn("Unchanged",await self.ask("recheck"))
        self.assertEqual(self.state["history"]["rules"]["status"],"venue_only")
    async def test_rules_do_not_depend_on_date(self):
        self.data["rules"]="Merry Shipmas"+VENUE
        out=await self.ask("Merry Shipmas 线上可以领吗")
        self.assertIn("仅线上参赛不符合条件",out)
        self.assertIn("未核实作品截止",out)
        self.assertNotIn("calendar.google",out)
    async def test_event_and_calendar(self):
        msg=await self.ask("Merry Shipmas 100 美元？北京时间")
        self.assertIn("未核实 $100",msg)
        self.assertIn("2026-12-20 15:59",msg)
        self.assertIn("20261220T075900Z",msg)
        self.assertIn("作品提交",msg)
        self.assertEqual(len(self.calls),2)
        self.assertNotIn("100 美元？",str(self.state))
    async def test_changed_and_lost(self):
        await self.ask("Shipmas")
        self.data["event"]="Merry Shipmas. $150 OpenAI API credits."
        report=await self.ask("recheck")
        self.assertIn("generic → named",report)
        self.assertIn("— → $150",report)
        self.assertTrue(self.calls[-1][1])
        self.data["event"]="error"
        self.assertIn("No reliable",await self.ask("recheck"))
        self.assertEqual(self.state["history"]["event"]["amount"],"$150")
        self.data["event"]=EVENT
        self.assertIn("named → generic",await self.ask("what changed"))
    async def test_control_deadline(self):
        self.data["rules"]="Offline"
        self.assertNotIn("calendar.google",await self.ask("Merry Shipmas"))
        self.data["rules"]=RULES
        self.assertNotIn("calendar.google",await answer("Merry Shipmas",{},self.fetch,datetime(2027,1,1,tzinfo=timezone.utc)))
    async def test_compare(self):
        txt=await self.ask("Compare all offers without a credit card")
        self.assertTrue(txt.startswith("Explicitly card-free · GitHub"))
        self.assertIn("$100 upfront",txt)
        self.assertIn("total cap $200",txt)
        self.assertIn("6 months",txt)
        self.assertIn("18+",txt)
        self.assertIn("payment method",txt)
    async def test_start(self):
        await self.ask("Google Cloud")
        m=await self.ask("started 2026-12-12 09:30 UTC+8")
        self.assertIn("2027-03-11 09:30",m)
        self.assertIn("calendar.google",m)
        self.assertNotIn("calendar.google",await self.ask("GCP 2026-13-33"))
    async def test_saved_state(self):
        await self.ask("AWS")
        self.assertIn("Unchanged",await self.ask("recheck"))
        await self.ask("forget")
        self.assertEqual(self.state,{})
        self.assertNotIn("upfront",await self.ask("recheck"))
    async def test_no_arbitrary_fetch(self):
        await self.ask("https://example.invalid/?private=abc")
        self.assertFalse(self.calls)
        await self.ask("https://luma.com/26pn0mh3?private=abc")
        self.assertEqual({k for k,_ in self.calls},{"event","rules"})
        self.assertNotIn("abc",str(self.state))
    async def test_chat_protocol(self):
        class Store(dict):
            def set(self,k,v):self[k]=v
            def remove(self,k):self.pop(k,None)
        sent=[]
        async def send(who,msg):
            sent.append((who,msg))
        ctx=SimpleNamespace(send=send,storage=Store())
        def message(c):return ChatMessage(timestamp=AT,msg_id=uuid4(),content=[c])
        with patch("protocol.track") as track, patch("protocol.answer",side_effect=self.fake_engine):
            start=message(StartSessionContent(type="start-session"))
            await receive(ctx,"user-a",start)
            self.assertEqual(len(sent),1)
            self.assertIsInstance(sent[0][1],ChatAcknowledgement)
            self.assertEqual(sent[0][1].acknowledged_msg_id,start.msg_id)
            track.assert_not_called()
            for user,q in (("user-a","AWS"),("user-b","recheck"),("user-a","recheck")):
                await receive(ctx,user,message(TextContent(type="text",text=q)))
            self.assertEqual(track.call_count,3)
            self.assertEqual(len(sent),7)
            self.assertIn("upfront",sent[2][1].content[0].text)
            self.assertEqual(sent[4][1].content[1].metadata["card_kind"],"form")
            self.assertIn("Unchanged",sent[6][1].content[0].text)
            self.assertEqual(CHAT.version,"0.3.0")
    async def fake_engine(self,q,state):
        return await answer(q,state,self.fetch,AT)

    async def test_preview_does_not_report_or_persist_a_test(self):
        ctx=SimpleNamespace(send=AsyncMock(),storage=unittest.mock.Mock())
        msg=ChatMessage(timestamp=AT,msg_id=uuid4(),content=[TextContent(type="text",text="@perkproof /preview Merry Shipmas")])
        with patch("protocol.track") as track, patch("protocol.answer",side_effect=self.fake_engine):
            await receive(ctx,"test-user",msg)
        track.assert_not_called()
        self.assertFalse(ctx.storage.mock_calls)
        self.assertIn("no usage ping",ctx.send.await_args.args[1].content[0].text)
        self.assertIn("unconfirmed",ctx.send.await_args.args[1].content[0].text)


if __name__=="__main__":
    unittest.main()
