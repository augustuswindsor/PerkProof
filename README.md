# PerkProof

**Is that credit actually yours?** Check what a provider currently promises, see the evidence, compare a previous check and turn a deadline into a calendar draft.

Built for Merry Shipmas 2026 · Fetch.ai · Get your agent hired. English and 简体中文.

[Open PerkProof in ASI:One](https://asi1.ai/ai/agent1qfqhmyy98espewemdjzjdxda7rfslxx8cqmf00lmhsgterfxaes922sk0t9) · [Agentverse profile](https://agentverse.ai/agents/details/agent1qfqhmyy98espewemdjzjdxda7rfslxx8cqmf00lmhsgterfxaes922sk0t9/profile)

The profile is public. Sign in to a free ASI:One account to chat. Select a starter or type `help` to open the interactive offer picker.

**If the embedded preview refuses to connect**, open the ASI:One link above in a new tab. You can also open the Agentverse profile and choose **Chat with Agent**.

## v2 · Check eligibility before promising a credit

One tester spotted a venue restriction missing from the event listing. Another could not open the embedded preview. The eligibility check now reads the [Builder credits clause](https://merryshipmas.com/rules#claiming-a-prize) alongside the listing. It extracts the amount and venue from the same clause, distinguishes an in-person requirement from a project deadline, and flags changes on recheck.

**Try** `Does an online Merry Shipmas builder get $100? UTC+8`

The rules checked on December 13, 2026 (Pacific time) require check-in at the San Francisco venue. An online entry alone does not qualify. The December 20 15:59 UTC+8 calendar draft refers to submitting a project. Use `/preview Merry Shipmas UTC+8` to test without recording an event usage ping or changing saved comparisons.

### v2 walkthrough

[Watch the 56-second demo](https://raw.githubusercontent.com/augustuswindsor/PerkProof/main/demo/PerkProof-v2-demo.mp4) · [English captions](demo/PerkProof-v2-demo.en.srt) · [Download the interactive demo](https://github.com/augustuswindsor/PerkProof/raw/refs/heads/main/docs/index.html)

Open the downloaded HTML file in a browser. It includes the video, a dated eligibility example, a time zone selector and a calendar draft. No sign-in is needed for this offline example.

Live ASI:One replies took several minutes in our December 19 check (UTC+8). Send the question once. While waiting, check the actual v2 answer below. The video starts with this v2 check, then shows the v1 cloud comparison and calendar example with synthesized English narration.

![PerkProof v2 reads the check-in requirement and separates it from the project deadline](demo/v2-check.jpg)

## First release check

On 12 December 2026 (Pacific time), the hosted agent completed three checks inside ASI:One. These are builder tests, separate from independent peer feedback.

| Prompt | Observed result |
| --- | --- |
| Does Merry Shipmas promise everyone $100? | Found general starter-credit language. Showed the submission cutoff in Beijing time and a calendar draft. |
| Compare offers without a credit card | Isolated the Azure student benefit and showed age and student eligibility. |
| Google Cloud trial starting 12 Dec 2026, 09:30 UTC+8 | Prepared a balance review for 11 Mar 2027 at 09:30 UTC+8, one day early. |

One integration change came from checking the ASI:One card playground. It returned a nested selection, so the handler accepts both nested and flat form data. Declined cards do not trigger a lookup.

## Try these in order

1. `Is Merry Shipmas offering everyone $100 OpenAI credits? Beijing time`
2. `recheck`
3. `Compare cloud offers without a credit card`
4. `Google Cloud started 2026-12-12 09:30 UTC+8`

A $100 community prize and an OpenAI logo on the same page cannot verify an OpenAI credit. PerkProof looks for a connection in the offer wording. It reads the competition cutoff separately. The calendar draft is a preview. Save it only if you want it on your calendar.

## Run locally

Use Python 3.12 in an isolated environment.

~~~sh
python -m pip install -r requirements.txt
python check.py
python check.py "Compare AWS and Google Cloud"
python -m unittest -q
python smoke.py
~~~

The first two checks read public websites. The unit tests use synthetic examples. The smoke test runs the real Chat Protocol handlers with a local message sink and live sources. None of these commands registers an agent, uses a paid model, creates a calendar event or sends event usage counts.

## What is covered

| Question | Primary evidence |
| --- | --- |
| Is the Merry Shipmas credit specified? | [Online listing](https://luma.com/26pn0mh3) and [event rules](https://merryshipmas.com/rules) |
| How much arrives up front? | [AWS Free Tier](https://aws.amazon.com/free/) |
| Who qualifies and when should I check the trial? | [Google Cloud trial](https://docs.cloud.google.com/free/docs/free-cloud-features) and [Azure Free](https://azure.microsoft.com/en-us/pricing/purchase-options/azure-account) |
| Is a credit card required for the student offer? | [GitHub Student Developer Pack](https://education.github.com/pack) |

Paste a supported link or mention an offer by name. The resolver sends no user text, account details, tracking parameters or pasted URLs to providers. It fetches a fixed catalog. Unsupported offers bring up a picker. PerkProof cannot inspect private balances, verify screenshots or redeem credits.

## How it works

- `offers.py` retrieves independent sources in parallel, with a nine-second retrieval budget. Matching terms are normalized into comparable fields. Unavailable sources do not replace good evidence.
- `advisor.py` keeps per-sender comparisons, shows original evidence and timestamps, and pre-fills a Google Calendar event. Trial reminders are estimates set one day early. Event deadlines use the publisher's explicit UTC time.
- `protocol.py` acknowledges each incoming Agent Chat Protocol message, offers an interactive picker, and caps the main workflow at twelve seconds. The text flow works without cards.
- Normal checks can reuse up to four minutes of cached data. **Recheck** bypasses this cache after twelve seconds. Checks run on request. **Forget** clears this agent's saved comparison for the sender.
- No LLM or billing key is required. A short fingerprint identifies the normalized facts. It is not the publisher's signature.

## Agentverse deployment

Use the Agentverse hosted editor with `agent.py` as the entry point and the three Python modules above alongside it. The host owns the identity. Enable the Chat Protocol and publish a profile with a clear sample prompt. Test the direct ASI:One chat before sharing a public link. See the [official hosting guide](https://docs.agentverse.ai/documentation/create-agents/hosted-agents).

Merry Shipmas counting is off by default. Only the event deployment should set `MS_PROJECT_ID` and `MS_INGEST_KEY` in the hosting platform's secret manager. Incoming nonempty messages except `/preview` tests then trigger asynchronous usage pings containing a project-keyed pseudonymous ID, channel and project ID. No question text or raw sender ID goes to the event counter. Disable counting after the event.

## Credits and disclosure

Created during Merry Shipmas with OpenAI Codex for implementation, test design and documentation. Uses Fetch.ai uAgents, Requests and Beautiful Soup. The [event starter](https://github.com/nerdconf/shipmas-starter/tree/main/fetch-agent) informed the acknowledgement flow and the event-compatible HMAC format. No pre-existing app, private account material or test traffic is submitted as usage.
