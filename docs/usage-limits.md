# Gotchu: usage limits

Date: 2026-12-08

## Why

Once Gotchu talks to a real AI, every message costs money. People will use it off topic ("write my essay"), try to talk it out of its instructions, or point a script at it. This change puts limits in place before any real AI is connected, so they're tested and ready.

## Scope

This is the first of two changes:

1. **This change:** rate limit, conversation cap, history trimming and the AI's written brief.
2. **Next change:** a real AI, so the brief can be tried for real. It uses one adapter for OpenAI-style APIs, set up first for a free NVIDIA Nemotron model on OpenRouter. Ollama, a local model that works offline, can use the same adapter later.

In: Layers 1 to 3 below. Layer 4 already exists and has tests.

Out:

- A spend ceiling, by choice.
- A cap on reply length and the choice of model. Both need a real AI adapter, so they come with change 2.
- Anything about deployment, including Redis and proxies.

## The layers

**Layer 1: checks before the AI**

- **Rate limit per visitor**, keyed on the store and IP address. It allows 10 messages a minute and 100 a day. Past that, `POST /api/v1/chat` returns 429 and the AI isn't called. This is the real protection against scripts.
- **Conversation cap.** A conversation can have at most 30 shopper messages. After that the server doesn't call the AI. It replies "That was a long chat, so let's start fresh. What are you looking for?" and returns a new `conversation_id`, which the widget already picks up. The cap only keeps one chat from growing forever. A script can get around it by leaving out `conversation_id`, which is why the rate limit matters.
- The existing 1000-character message limit stays.

**Layer 2: keep each AI call small**

- The server still stores the full conversation, which the cap keeps bounded, but it only sends the AI the last 12 turns.
- The trimmed window always starts on a shopper message. It never starts halfway through a search and its results, because real AIs reject that.

**Layer 3: the AI's brief**

- Core holds a default brief that works for any store: "You are the shopping assistant for {store name}. Only help shoppers find and buy products from this store. If asked about anything else, say in one sentence that you can only help with shopping here."
- Each store can add its own lines with `instructions:` in its YAML.
- Shopper text never goes into the brief.
- The fake AI ignores the brief, so it does nothing until change 2. This change only makes sure it's built and handed to the AI.

**Layer 4: rules the AI can't break.** Already built and tested: the AI can only ask for a search, the budget is applied in code, and there are at most 3 searches per message.

## Config

Each store's YAML gets an optional `limits:` block and an optional `instructions:` field. The defaults are the numbers above:

```yaml
limits:
  messages_per_minute: 10
  messages_per_day: 100
  messages_per_conversation: 30
  history_turns: 12
instructions: |
  Extra lines for this store's brief.
```

## Where things go

- The trimming, the conversation cap and the default brief live in `core/`, because they're business rules that should hold whatever AI is plugged in.
- The rate limit lives in `api/`. It needs the visitor's IP address, which is an HTTP detail that `core/` mustn't know about. It runs only on `POST /chat`, inside the CORS handling, so the browser can read the 429 response.
- Rate limit counts are kept in memory, one set per running server, with old entries cleared out. They move to Redis along with chat history when we deploy. It's hand-written, so no new package is needed.
- **Widget:** on a 429 response it says "You're sending messages quickly. Please wait a moment and try again." instead of the generic error.

## Known limits

- Behind a proxy or load balancer, every shopper looks like the same IP address. Deployment needs to read the real address from the proxy's header.
- Rate limit counts reset when the server restarts, and they aren't shared between servers.

## Done when

1. Tests cover: the 11th message in a minute gets 429, the 31st message in a chat starts a fresh one without calling the AI, the AI only sees the last 12 turns starting on a shopper message, the brief includes the store name and any extra lines, and the widget shows the 429 message.
2. All the existing checks still pass: pytest, ruff, mypy, lint-imports and the widget's checks.
3. The change stays under about 400 lines. If it doesn't, the brief splits into its own change.
