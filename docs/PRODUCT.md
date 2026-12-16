# PRODUCT — uap

## One-liner
Describe the agent you want in chat. Add your own API key. Go live in minutes, with full cost transparency and no markup on AI usage.

## Problem
Building a useful AI agent today needs code, API setup, hosting and monitoring. Non-engineers cannot do it, and agencies/freelancers waste hours per client on the same plumbing.

## Target users (priority order)
1. **Agencies, freelancers, automation consultants** — build agents for many clients; value speed, white-label and client workspaces (later).
2. **Small businesses and creators** — want a FAQ / lead / booking / reminder assistant on Telegram or their website without engineers.

Not targeting yet: individual consumers (B2C), enterprise procurement.

## End product (what the user gets)
A hosted web app where a user can:
1. Sign up and create a workspace.
2. Connect their own LLM provider key through a guided wizard (key is encrypted; only the last 4 characters are ever shown).
3. Chat with the **Builder** to describe an agent. The Builder asks a few questions, drafts an Agent Spec, shows it in human-readable form, runs auto-generated test conversations and fixes problems.
4. Upload knowledge (PDF, text, markdown, URLs). The agent answers grounded in it, with citations and a safe "I don't know" fallback.
5. Test in a console, then deploy to Telegram (private chats and groups) and an embeddable web widget.
6. See per-agent cost (tokens and estimated money on their own key) and conversations; set spend caps; use a one-click kill switch.
7. Edit the agent later by chatting ("answer in Hinglish"). Every change is a new version with rollback.

## Core concepts
Workspace (tenant) · User/Membership · Agent · Agent Spec · Agent Version · Provider Key · Channel · Knowledge Source · Conversation · Run · Usage Event · Spend Cap.

## Differentiators
- Zero markup on AI usage (user pays the provider directly), per-agent cost dashboard, spend caps.
- Guided key setup (the biggest BYOK friction point).
- Time-to-first-live-agent under 15 minutes.
- Safe by default: guardrails, grounded answers, approvals, kill switch.
- Hinglish / local-language friendly.

## Agent types
- `qa` — knowledge-grounded Q&A / FAQ with a persona. (v1)
- `task` — tool-using agent with an allowlisted tool set (reminders, Google Sheets append, HTTP to allowlisted domains, human handoff). (v1 basic)
- `workflow` — scheduled / multi-step / approval flows, durable. (later)
- `builder` — internal meta-agent that creates and edits specs. (v1)

## Release scope
- **Alpha (private, ~Jan 2027):** dev auth stub, key vault, basic builder, `qa` agent, Telegram, simple knowledge base, cost log, spend cap, kill switch.
- **Beta (Feb–Mar 2027):** web widget, templates, onboarding wizard, evals, billing (test mode), docs.
- **Launch (Apr 2027):** plans (Free/Pro), limited lifetime deal, public docs, status page.
- **Later:** agency plan (client workspaces, white-label), WhatsApp (business-purpose bots only), curated MCP integrations, template marketplace, workflow agents, managed credits, self-hosted license, SSO/SCIM.

## Non-goals (v1)
No code-execution tool. No arbitrary user-supplied tools or MCP servers. No resale of LLM tokens. No multi-agent teams. No native mobile app.

## Business model (context only)
Platform subscription (Free / Pro / Agency) plus optional add-ons. AI usage is billed by the provider directly to the user. Free tier shows "Made with" branding. Any lifetime deal is capped.

## UX principles
1. First live agent in under 15 minutes.
2. Cost is always visible.
3. Plain language, no jargon.
4. Safe defaults; destructive actions need confirmation.
5. Every agent change is versioned and reversible.

## Success metrics
Time-to-first-live-agent · % of signups reaching a live agent · weekly active agents · free→paid conversion · MRR · churn · cost-estimate accuracy · Builder valid-spec rate · incident count.
