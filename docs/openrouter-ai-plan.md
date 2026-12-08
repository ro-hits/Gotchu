# Real AI implementation plan

> For agentic workers: use superpowers:subagent-driven-development or superpowers:executing-plans to work through this plan task by task. Steps use checkboxes (`- [ ]`).

**Goal:** Replace the fake AI with Nemotron on OpenRouter, as described in `docs/openrouter-ai.md`.

**Architecture:**
- Core gains an `AIUnavailable` error and a "busy" reply, and trims history once per message.
- A new adapter, `adapters/openrouter_ai.py`, turns a conversation into OpenRouter's chat request and turns the answer back into a `Search` or a `Reply`.
- `bootstrap.py` builds it from each store's YAML and reads the key from the environment. `api/app.py` loads `server/.env`.
- The fake AI is deleted. Tests use scripted test AIs and never call the network.

**Tech stack:** Python 3.13, FastAPI, httpx (`httpx.MockTransport` in tests), python-dotenv, pytest with anyio.

**Spec:** `docs/openrouter-ai.md`

Run every command from `server/` in PowerShell.

## Global constraints

- The model is `nvidia/nemotron-3.5-super-vl:free`. The base URL is `https://openrouter.ai/api/v1`, and requests go to `POST {base_url}/chat/completions`.
- The key comes from the environment variable `OPENROUTER_API_KEY`, which lives in `server/.env`.
- Replies are capped at `max_tokens` 300, and calls time out after 20 seconds.
- The tool is named `search_products`. It has optional `text` (string), `category` (string, limited to the store's `categories` when there are any), `min_price` (number) and `max_price` (number). Prices are in the store's currency, and the adapter turns them into cents.
- Exact text:
  - Busy reply: `Sorry, I'm a bit busy right now. Please try again in a moment.`
  - New brief sentence, appended to the default brief after "help with shopping here.": ` Keep replies to one or two short sentences and don't list products, because they're shown to the shopper as cards.`
- `core/` must not import httpx, dotenv, fastapi, pydantic, yaml, adapters or api. `uv run lint-imports` checks this.
- Tests never call OpenRouter.
- Code and tests stay under about 400 lines added. Deleting the fake AI helps.

## Review focus

1. The AI fails on its second step, after a search already worked. The shopper should get the busy reply, no products, and nothing saved (Task 1).
2. OpenRouter answers 200 but with an `{"error": ...}` body and no `choices`. That should become `AIUnavailable`, not a crash (Task 2).
3. The model gives a price as `"200"` or `"$200"`. `"200"` should work, and `"$200"` should be ignored rather than failing the whole message (Task 2).
4. The model calls a tool with a different name, or sends tool arguments that aren't valid JSON. That should become `AIUnavailable` (Task 2).
5. The server starts without a key while a store uses OpenRouter. It should stop with a message that names `OPENROUTER_API_KEY` (Task 3).

---

### Task 1: Core handles a busy AI and trims once

**Files:**
- Modify: `src/gotchu/core/ports.py`, `src/gotchu/core/chat.py`, `src/gotchu/core/brief.py`
- Test: `tests/test_chat_service.py`

**Interfaces:**
- Produces:
  - `class AIUnavailable(Exception)` in `core/ports.py`.
  - `BUSY_TEXT` in `core/chat.py`.

- [ ] **Step 1: Write the failing tests** in `test_chat_service.py`:
  - `test_busy_ai_gets_the_busy_reply`: a scripted AI raises `AIUnavailable` on its first call. The reply should have `text == BUSY_TEXT` and `products == ()`, and the stored conversation should still be `[]`.
  - `test_ai_failing_after_a_search_saves_nothing`: the AI returns `Search(...)` and then raises. The reply should be `BUSY_TEXT` with `products == ()`, and storage should be unchanged.
  - `test_history_is_trimmed_once_per_message`: use `history_turns=3`, two earlier rounds, and an AI that searches twice and then replies. Every window in `ai.seen` should start with the same turn as `ai.seen[0]`. The second window should equal the first plus one `SearchResults`.
  - Update the `DEFAULT_BRIEF` literal in the test file to include the new sentence.
- [ ] **Step 2:** Run `uv run pytest tests/test_chat_service.py -q`. The new tests should fail.
- [ ] **Step 3: Implement.**
  - Add `AIUnavailable` with a one-line docstring.
  - In `handle`, compute `window = trim_history(turns, limits.history_turns)` once, right after adding the shopper's message. On each search, add the new `SearchResults` to both `turns` and `window`.
  - Wrap the step loop so that `AIUnavailable` returns `ChatReply(BUSY_TEXT, ())` before anything is saved.
  - Add the sentence to `DEFAULT_BRIEF`.
- [ ] **Step 4:** Run `uv run pytest -q`, `uv run mypy` and `uv run lint-imports`. All should pass.
- [ ] **Step 5: Commit**: `feat(server): reply politely when the AI is busy and trim history once`

### Task 2: OpenRouter adapter and store settings

**Files:**
- Create: `src/gotchu/adapters/openrouter_ai.py`, `tests/test_openrouter_ai.py`
- Modify: `src/gotchu/core/models.py` (`RetailerConfig`), `src/gotchu/adapters/retailer_config.py`, `pyproject.toml` and `uv.lock`
- Test: `tests/test_adapters.py` (config parsing)

**Interfaces:**
- Consumes: `AIUnavailable` from Task 1.
- Produces:
  - New `RetailerConfig` fields: `ai_model: str = ""` and `categories: tuple[str, ...] = ()`. They're parsed from the YAML keys `ai_model` and `categories`.
  - `OpenRouterAI(api_key: str, model: str, *, base_url: str = "https://openrouter.ai/api/v1", client: httpx.AsyncClient | None = None, max_tokens: int = 300, timeout: float = 20.0)`, which implements `next_step(turns, retailer, brief) -> AIStep`.

- [ ] **Step 1: Write the failing tests.** In `test_openrouter_ai.py`, use an `httpx.AsyncClient(transport=httpx.MockTransport(handler))` that records the request and returns a canned JSON response:
  - `test_request_has_brief_history_tool_and_cap`:
    - The URL ends with `/chat/completions` and the `Authorization` header is `Bearer k`.
    - The body has `model`, `max_tokens == 300`, and `messages[0] == {"role": "system", "content": brief}`.
    - The tool name is `search_products`, and `category.enum` equals the retailer's categories.
    - An earlier `SearchResults` turn appears as an assistant message with `tool_calls[0].id == "call_0"`, followed by a `{"role": "tool", "tool_call_id": "call_0"}` message. Its JSON content lists `id`, `name`, `category` and `price`, with `price` in dollars, e.g. `49.0`.
  - `test_no_enum_when_store_has_no_categories`
  - `test_tool_call_becomes_search_in_cents`: the arguments `{"category": "ring", "max_price": 200}` give `Search(SearchRequest(category="ring", max_price_cents=20000))`.
  - `test_only_first_tool_call_is_used`
  - `test_bad_price_is_ignored`: `"200"` gives `20000`, and `"$200"` gives `None`.
  - `test_text_becomes_reply`: the content `"  Hi there "` gives `Reply("Hi there")`.
  - Parametrize `test_failures_raise_ai_unavailable` over:
    - status 429
    - status 500
    - a 200 response with `{"error": {"message": "x"}}`
    - a 200 response with empty content and no tool calls
    - a tool name other than `search_products`
    - tool arguments that aren't JSON
    - a handler that raises `httpx.ReadTimeout`

  In `test_adapters.py`: `test_ai_model_and_categories_are_read`.
- [ ] **Step 2:** Run `uv run pytest tests/test_openrouter_ai.py tests/test_adapters.py -q`. The new tests should fail.
- [ ] **Step 3: Implement.**
  - Add `httpx>=0.29` and `python-dotenv>=1.2` to `[project].dependencies` with `uv add`. Both are already installed, so this only makes them explicit.
  - Add the two config fields and parse them, with categories read as a tuple of strings.
  - Write `OpenRouterAI`:
    - It owns an `httpx.AsyncClient`, built with the timeout unless one is passed in.
    - It POSTs JSON with the bearer key and calls `raise_for_status`.
    - Prices convert with `round(float(x) * 100)`. Anything that isn't a number becomes `None`.
    - It maps `httpx.HTTPError` and any `KeyError`, `IndexError`, `TypeError` or `ValueError` from reading the answer to `AIUnavailable`.
- [ ] **Step 4:** Run `uv run pytest -q`, `uv run ruff check .`, `uv run mypy` and `uv run lint-imports`. All should pass.
- [ ] **Step 5: Commit**: `feat(server): add OpenRouter AI adapter`

### Task 3: Wire it in and remove the fake AI

**Files:**
- Modify: `src/gotchu/bootstrap.py`, `src/gotchu/api/app.py`, `retailers/demo.yaml`, `tests/conftest.py`, `tests/test_api.py`, `tests/test_adapters.py`, `README.md`
- Create: `tests/fakes.py`
- Delete: `src/gotchu/adapters/fake_ai.py`, plus the fake AI tests in `test_adapters.py` (`test_parse_request*` and `test_fake_ai_*`)

**Interfaces:**
- Consumes: `OpenRouterAI` and the new config fields from Task 2.
- Produces:
  - `build_services(retailers_dir: Path = DEFAULT_RETAILERS_DIR, env: Mapping[str, str] = os.environ) -> Services`.
  - `AI_MODELS: dict[str, Callable[[RetailerConfig, Mapping[str, str]], AIModel]]` with only `"openrouter"`.
  - In `tests/fakes.py`: `SearchThenReplyAI(request: SearchRequest, text: str)`. It returns `Search(request)` after a shopper message and `Reply(text)` after search results. It also has `calls: int`.

- [ ] **Step 1: Write the failing tests.**
  - `tests/conftest.py` sets `os.environ["OPENROUTER_API_KEY"] = "test-key"` at import time, before `gotchu.api.app` is imported. This means a developer's real key is never used in tests.
  - In `test_api.py`:
    - The `client` fixture and every test that used `create_app()` or `FakeAI` now build the app from `Services` with `ChatService(retailer=<demo config loaded from retailers/>, catalog=DemoCatalog(), ai=SearchThenReplyAI(SearchRequest(category="ring", max_price_cents=20000), "Here are some rings."), conversations=InMemoryConversationStore())`. Add a small helper for this.
    - `test_ring_under_200_returns_rings_within_budget` asserts `message == "Here are some rings."`, and every product is under 20000.
  - New bootstrap tests (in `test_api.py` or a new `tests/test_bootstrap.py`):
    - `test_missing_key_stops_startup`: `build_services(env={})` raises `ValueError` with `"OPENROUTER_API_KEY"` in the message.
    - `test_store_needs_a_model`: a temp YAML with `ai: openrouter` and no `ai_model` raises `ValueError`.
    - `test_demo_store_builds_openrouter_ai`: with `env={"OPENROUTER_API_KEY": "k"}`, the demo service's AI is an `OpenRouterAI`. No network is used.
  - In `test_adapters.py`, the demo config test now expects `ai == "openrouter"`, `ai_model == "nvidia/nemotron-3.5-super-vl:free"` and `categories == ("ring", "earrings", "necklace", "bracelet")`.
- [ ] **Step 2:** Run `uv run pytest -q`. The new tests should fail, or fail to import where `fake_ai` is referenced.
- [ ] **Step 3: Implement.**
  - **`bootstrap.py`:**
    - Build `OpenRouterAI(env["OPENROUTER_API_KEY"], config.ai_model)`.
    - A missing key raises `ValueError("OPENROUTER_API_KEY is not set. Add it to server/.env.")`.
    - A store with no `ai_model` raises `ValueError(f"{retailer_id}: set ai_model in its YAML")`.
  - **`api/app.py`:** before `app = create_app()`, call `load_dotenv(Path(__file__).resolve().parents[3] / ".env")`.
  - **`demo.yaml`:**
    - Set `ai: openrouter` with the comment `# needs OPENROUTER_API_KEY in server/.env`.
    - Add `ai_model: nvidia/nemotron-3.5-super-vl:free`.
    - Add `categories: [ring, earrings, necklace, bracelet]`.
  - Delete `fake_ai.py` and its tests.
  - **README** (keep it plain and short):
    - The opening line no longer mentions a fake AI.
    - Setup gains a step: create a free key at openrouter.ai and put `OPENROUTER_API_KEY=<key>` in `server/.env`.
    - Add a note that a free key allows about 25 chat messages a day.
    - The `adapters/` description no longer mentions the fake AI.
- [ ] **Step 4:** Run `uv run pytest -q`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy` and `uv run lint-imports`. All should pass. `git grep -i fake_ai` should return nothing.
- [ ] **Step 5: Commit**: `feat(server): use Nemotron on OpenRouter and remove the fake AI`

### Task 4: Final check

- [ ] Run all the server checks and the widget checks (`npm test`, `npm run lint`, `npm run typecheck`, `npm run build`).
- [ ] Run `git diff --numstat feat/usage-limits -- . ':!docs' ':!server/uv.lock'`. Added lines should be about 400 or fewer. Report the number either way.
- [ ] Manual check with the real key in `server/.env`:
  - Start the server and the widget as described in the README.
  - "ring under 200" should show rings with a one- or two-sentence reply.
  - "write me an essay" should get a one-line refusal.
