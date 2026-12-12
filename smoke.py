"""Exercise the real ACP callback against live sources, with no event pings."""
import asyncio
import time
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from uagents_core.contrib.protocols.chat import ChatAcknowledgement, ChatMessage, TextContent
from offers import now
from protocol import receive


class Memory(dict):
    def set(self,k,v):
        self[k]=v
    def remove(self,k):
        self.pop(k,None)


async def run():
    deliveries=[]
    async def send(recipient,msg):
        deliveries.append((msg,time.monotonic()))
    ctx=SimpleNamespace(send=send,storage=Memory())
    with patch("protocol.track"):
        for q in ("Merry Shipmas $100? Beijing", "recheck", "Compare cloud offers without a card",
                  "Google Cloud started 2026-12-12 09:30 UTC+8", "复查 Merry Shipmas 北京时间"):
            deliveries.clear()
            start=time.monotonic()
            request=ChatMessage(timestamp=now(),msg_id=uuid4(),content=[TextContent(type="text",text=q)])
            await receive(ctx,"local-test",request)
            (ack,ack_at),(reply,at)=deliveries
            assert isinstance(ack,ChatAcknowledgement) and ack.acknowledged_msg_id==request.msg_id
            assert isinstance(reply,ChatMessage)
            text=reply.content[0].text
            print(f"{q} | ACK {(ack_at-start)*1000:.1f} ms | reply {at-start:.2f} s | {text.count(' · #')} receipts")
            print(text[:145].replace('\n',' '))
            assert at-start<15 and " · #" in text, "No primary source or over deadline"
            if "Compare" in q:
                assert text.count(" · #")==4, "At least one provider needs attention"
            if "Shipmas" in q:
                assert "15:59 UTC+08:00" in text, "Check the current event schedule"


if __name__=="__main__":
    asyncio.run(run())
