"""Run the real PerkProof workflow without publishing an agent or sending usage pings."""
import asyncio
import sys

from advisor import answer


async def main():
    history={}
    if len(sys.argv)>1:
        print(await answer(" ".join(sys.argv[1:]),history))
        return
    print("PerkProof  /  English · 中文    |    Try: Merry Shipmas $100? UTC+8    |    exit")
    while True:
        try:
            question=input("\nYou > ").strip()
        except (EOFError,KeyboardInterrupt):
            break
        if question.lower() in ("exit","quit","退出"):
            break
        print("\n"+await answer(question,history))


if __name__=="__main__":
    asyncio.run(main())
