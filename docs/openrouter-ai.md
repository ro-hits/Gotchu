# Gotchu: first real AI (Nemotron on OpenRouter)

Date: 2026-12-08

## Why

So far Gotchu has run on a fake AI that pattern-matches phrases like "ring under 200". This change replaces it with a real model, at no cost, so the shopping flow and the AI's brief (from `docs/usage-limits.md`) work for real. The fake AI is removed completely.

## Choosing the model

On 2026-12-08 we tried OpenRouter's free models that support tool calling. We used the same brief and the same `search_products` tool for each:

| Model | "ring under 200" | "write me an essay" | Speed |
| --- | --- | --- | --- |
| `google/gemma-4-31b-it:free` | busy (429) on all 3 tries | busy | n/a |
| `nvidia/nemotron-3.5-super-vl:free` | searched rings up to $200 | one-line refusal | 1–2 s |
| `nvidia/nemotron-3-ultra-550b-a55b:free` | searched rings up to $200 | two-sentence refusal | 3–7 s |
| `nvidia/nemotron-3.5-lightning:free` | searched rings up to $200 | one-line refusal | 3–5 s |

- **We use `nvidia/nemotron-3.5-super-vl:free`.** It was the fastest, it followed the brief most closely, and it turned "nothing crazy expensive" into a price limit on its own.
- **Gemma failed for a reason that isn't about quality.** All free Gemma traffic shares one capacity pool at Google, and that pool was full.
- **Changing models is one line.** The model is a single setting in the store's YAML.

## How we call it

- **One adapter, plain HTTP.** We call OpenRouter's OpenAI-style chat API with `httpx`, which FastAPI already installs. We don't add the `openai` package. Ollama can reuse the adapter later with a different address.
- **The key.** `OPENROUTER_API_KEY` goes in `server/.env`, which git ignores, and is loaded with `python-dotenv` (already installed, now listed as a dependency). Each person uses their own key. If the key is missing, the server stops at startup with a clear message.

The adapter is `adapters/openrouter_ai.py`. Each call to `next_step(turns, retailer, brief)` sends:

- the brief as the system message
- the trimmed conversation:
  - each shopper message becomes a `user` message
  - each assistant message becomes an `assistant` message
  - each earlier search becomes an assistant tool call plus a tool message listing what was found (id, name, category, price)
- one tool, `search_products`, with optional `text`, `category`, `min_price` and `max_price`:
  - `category` is limited to the store's categories, so "ring" can't also match earrings.
  - Prices are in the store's currency, and the adapter turns them into cents.
- a reply cap of 300 tokens and a 20-second timeout

If the model calls the tool, the adapter returns a `Search`. If it writes text, it returns a `Reply`. If it asks for several searches at once, only the first is used.

## Config changes

- A store sets `ai: openrouter`, `ai_model: <model id>` and `categories: [...]` in its YAML. `demo.yaml` gets the model above and the demo catalog's four categories.
- The fake AI (`adapters/fake_ai.py`) and its tests are deleted. Tests that need an AI use a small scripted test AI, which already exists in `test_chat_service.py`. Tests never call OpenRouter.

## Brief change

When we tried the models, they listed the products in their text even though the widget already shows product cards. The default brief from change 1 gets one more sentence:

> Keep replies to one or two short sentences and don't list products, because they're shown to the shopper as cards.

## When the AI fails

- **Errors are turned into one type.** OpenRouter can return 429 (busy), another HTTP error, a timeout, or a reply we can't read. The adapter turns all of these into `AIUnavailable`, which is defined in `core/`.
- **Core catches it.** `ChatService` replies "Sorry, I'm a bit busy right now. Please try again in a moment." It doesn't save that message, so the shopper can just send it again.
- **The widget needs no change.**

History is now trimmed once per message instead of on every search step, which was held over from change 1.

## What this means for the team

- Running the demo now needs an OpenRouter key in `server/.env`. The README setup gets that step.
- A free key allows 50 requests a day. One chat message uses 2 requests (search, then reply), so that's about 25 messages a day per person. If that's too tight, buying $10 of credit once raises the limit to 1,000 requests a day.
- CI never calls the real model, so it needs no key.

## Out of scope

- A backup model, a spend ceiling, streaming replies, Claude and Ollama.

## Done when

1. Tests with fake OpenRouter responses, needing no network or key, cover:
   - the request contents (brief, history, tool with categories, reply cap)
   - a tool call becoming a search, with prices turned into cents
   - text becoming a reply
   - 429, a timeout and garbage each becoming `AIUnavailable`
   - the busy message, with nothing saved
   - history trimmed once per message
   - a missing key stopping startup
2. All checks pass, and nothing references the fake AI.
3. A manual check with a real key works:
   - "ring under 200" shows rings with a short reply.
   - "write me an essay" gets a one-line refusal.
4. The change stays under about 400 lines, not counting docs. Deleting the fake AI helps.
