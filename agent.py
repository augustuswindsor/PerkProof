"""Run this entry point on Agentverse Hosted. Local users should use check.py."""
from uagents import Agent
from protocol import CHAT

agent = Agent()
agent.include(CHAT, publish_manifest=True)

if __name__ == "__main__":
    agent.run()
