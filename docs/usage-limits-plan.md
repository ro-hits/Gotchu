# Usage limits implementation plan

> For agentic workers: use superpowers:subagent-driven-development or superpowers:executing-plans to work through this plan task by task. Steps use checkboxes (`- [ ]`) so you can track progress.

**Goal:** Add a rate limit, a conversation cap, history trimming and the AI's brief, as described in `docs/usage-limits.md`.

**Architecture:** The limits and the brief are part of each store's config (`RetailerConfig`). Core trims the history, enforces the cap and builds the brief. The API layer runs the rate limit, because it needs the visitor's IP. The widget shows a friendly message on a 429.

**Tech stack:** Python 3.13, FastAPI, pytest with anyio, and Preact with Vitest. No new dependencies.

**Spec:** `docs/usage-limits.md`

Run every server command from `server/` and every widget command from `widget/`, in PowerShell.

## Global constraints

- Default limits: `messages_per_minute: 10`, `messages_per_day: 100`, `messages_per_conversation: 30`, `history_turns: 12`.
- `core/` must not import `fastapi`, `starlette`, `pydantic`, `yaml` or anything in `adapters/` or `api/`. `uv run lint-imports` checks this.
- Exact text:
  - Fresh start: `That was a long chat, so let's start fresh. What are you looking for?`
  - Widget 429: `You're sending messages quickly. Please wait a moment and try again.`
  - Default brief: `You are the shopping assistant for {name}. Only help shoppers find and buy products from this store. If asked about anything else, say in one sentence that you can only help with shopping here.`
- Shopper text never goes into the brief.
- The whole change stays under about 400 lines.

## Review focus

These cases aren't covered by the spec's "done when" list, but they're likely to cause problems. Each one has a test in the task that owns the code.

1. A limit of 0 or a negative number in YAML should fail when the config loads, rather than quietly blocking every shopper (Task 1).
2. A request the rate limit rejects must not count against the limit, so a shopper who waits a minute gets through (Task 4).
3. If `history_turns` is smaller than the current message plus its search results, the AI must still see the current message (Task 2).
4. Rate limit counts are kept per store and per IP. One visitor must not use up another visitor's allowance (Task 4).
5. If the request has no client address, use `"unknown"` as the key rather than crashing (Task 4).

---

### Task 1: Limits and brief in store config

**Files:**
- Modify: `server/src/gotchu/core/models.py`
- Modify: `server/src/gotchu/adapters/retailer_config.py`
- Modify: `server/retailers/demo.yaml`
- Modify: `README.md`, the `server/retailers/` line, to mention limits and instructions
- Test: `server/tests/test_adapters.py`

**Interfaces:**
- Produces:
  - `UsageLimits`, a frozen dataclass in `core/models.py` with `messages_per_minute: int = 10`, `messages_per_day: int = 100`, `messages_per_conversation: int = 30` and `history_turns: int = 12`.
  - New `RetailerConfig` fields: `limits: UsageLimits = field(default_factory=UsageLimits)` and `instructions: str = ""`.

- [ ] **Step 1: Write the failing tests** in `test_adapters.py`:
  - `test_limits_default_when_missing`: parse `{"name": "X", "store": "demo", "ai": "fake"}` with `parse_retailer("x", ...)`. Expect `config.limits == UsageLimits()` and `config.instructions == ""`.
  - `test_limits_and_instructions_are_read`: pass `limits: {messages_per_minute: 5, history_turns: 4}` and `instructions: "Mention free shipping."`. Expect `limits.messages_per_minute == 5`, `limits.history_turns == 4`, `limits.messages_per_day == 100` and the instructions string unchanged.
  - `test_limits_must_be_positive`: parametrize over the four keys with the value `0`. Expect `pytest.raises(ValueError)`.
- [ ] **Step 2:** Run `uv run pytest tests/test_adapters.py -q`. The three new tests should fail.
- [ ] **Step 3:** Add `UsageLimits` and the two fields. In `parse_retailer`, read the optional `limits:` mapping, pass only the keys that are present and convert each with `int()`. Raise `ValueError(f"{retailer_id}: {key} must be at least 1")` for any value below 1. Read `instructions` with a default of `""`. Add the `limits:` block with the default values to `demo.yaml`, but no `instructions` line.
- [ ] **Step 4:** Run `uv run pytest -q`. Everything should pass.
- [ ] **Step 5: Commit**: `feat(server): add usage limits and instructions to store config`

### Task 2: History trimming and the conversation cap

**Files:**
- Create: `server/src/gotchu/core/history.py`
- Modify: `server/src/gotchu/core/chat.py` and `server/src/gotchu/core/models.py` (`ChatReply`)
- Modify: `server/src/gotchu/api/app.py` (the new conversation id)
- Test: `server/tests/test_chat_service.py` and `server/tests/test_api.py`

**Interfaces:**
- Consumes: `UsageLimits` and `RetailerConfig.limits` from Task 1.
- Produces:
  - `trim_history(turns: Sequence[Turn], max_turns: int) -> list[Turn]` in `core/history.py`.
  - `ChatReply` gains `new_conversation: bool = False`.
  - `FRESH_START_TEXT` in `core/chat.py`.

- [ ] **Step 1: Write the failing tests.**
  - In a new `tests/test_history.py`:
    - `test_short_history_is_unchanged`
    - `test_keeps_last_turns_starting_on_a_shopper_message`: build 3 rounds of `[UserMessage, SearchResults, AssistantMessage]` and trim to 5. Expect the result to start with the third round's `UserMessage`, so its length is 3. A window of 5 would start on a `SearchResults` turn, so it moves forward to the next `UserMessage`.
    - `test_current_message_is_never_cut`: use `[..., UserMessage("now"), SearchResults, SearchResults]` with `max_turns=2`. Expect the result to start with `UserMessage("now")`, so its length is 3.
  - In `test_chat_service.py`:
    - `test_ai_sees_trimmed_history`: use a retailer with `history_turns=3` and two earlier rounds. Expect `ai.seen[0]` to have at most 3 turns and start with a `UserMessage`.
    - `test_cap_starts_a_fresh_chat_without_calling_the_ai`: use `messages_per_conversation=2` and a `ScriptedAI` with two replies. Send three messages. The third reply should have `text == FRESH_START_TEXT`, `new_conversation is True` and `products == ()`. The AI should have been called twice and the stored conversation should still hold only 2 `UserMessage`s.
  - In `test_api.py`:
    - `test_cap_returns_a_new_conversation_id`: use `Services` built with one `ChatService` whose retailer has `messages_per_conversation=1`. The second message should come back with a `conversation_id` different from the first.
- [ ] **Step 2:** Run `uv run pytest -q`. The new tests should fail.
- [ ] **Step 3:** Implement `trim_history` like this. Start at `max(0, len(turns) - max_turns)` and move forward to the next `UserMessage`. Then clamp the start so it's no later than the index of the last `UserMessage`. If there's no `UserMessage` at all, return the last `max_turns` turns.

  In `ChatService.handle`, check the cap first. If the stored turns already contain `limits.messages_per_conversation` `UserMessage`s, return `ChatReply(FRESH_START_TEXT, (), new_conversation=True)` without saving or calling the AI. Otherwise pass `trim_history(turns, limits.history_turns)` to every `next_step` call.

  In `app.py`, when `reply.new_conversation` is true, respond with a fresh `uuid4()`.
- [ ] **Step 4:** Run `uv run pytest -q`, `uv run mypy` and `uv run lint-imports`. All should pass.
- [ ] **Step 5: Commit**: `feat(server): trim history sent to the AI and cap conversation length`

### Task 3: The AI's brief

**Files:**
- Create: `server/src/gotchu/core/brief.py`
- Modify: `server/src/gotchu/core/ports.py`, `server/src/gotchu/core/chat.py` and `server/src/gotchu/adapters/fake_ai.py`
- Test: `server/tests/test_chat_service.py` (and update `ScriptedAI` there)

**Interfaces:**
- Consumes: `RetailerConfig.instructions` from Task 1.
- Produces:
  - `build_brief(retailer: RetailerConfig) -> str` in `core/brief.py`.
  - `AIModel.next_step(self, turns: Sequence[Turn], retailer: RetailerConfig, brief: str) -> AIStep`. Change 2 depends on this signature.

- [ ] **Step 1: Write the failing tests.**
  - `test_brief_names_the_store`: expect `build_brief(RETAILER)` to equal the default brief with `{name}` replaced by `"Test"`.
  - `test_brief_adds_store_instructions`: with `instructions="Mention free shipping."`, expect the brief to end with `"\n\nMention free shipping."`.
  - `test_ai_receives_the_brief`: `ScriptedAI` records `brief`. After one message, the recorded brief should equal `build_brief(RETAILER)`.
- [ ] **Step 2:** Run `uv run pytest -q`. The new tests should fail.
- [ ] **Step 3:** Implement `build_brief` using the default brief from Global constraints. Change the port signature, have `ChatService` build the brief once in `__init__` and pass it on every call, and add the `brief` parameter to `FakeAI.next_step` (it ignores it).
- [ ] **Step 4:** Run `uv run pytest -q`, `uv run mypy` and `uv run lint-imports`. All should pass.
- [ ] **Step 5: Commit**: `feat(server): give the AI a brief that keeps it on shopping`

### Task 4: Rate limit on the chat route

**Files:**
- Create: `server/src/gotchu/api/rate_limit.py`
- Modify: `server/src/gotchu/api/app.py`
- Test: create `server/tests/test_rate_limit.py`, modify `server/tests/test_api.py`

**Interfaces:**
- Consumes: `UsageLimits` from Task 1.
- Produces:
  - `RateLimiter(clock: Callable[[], float] = time.monotonic, max_keys: int = 10_000)` with `allow(self, key: str, limits: UsageLimits) -> bool`.
  - `create_app(services: Services | None = None, rate_limiter: RateLimiter | None = None) -> FastAPI`.

- [ ] **Step 1: Write the failing tests** in `test_rate_limit.py`, using a fake clock:
  - `test_eleventh_message_in_a_minute_is_refused`: the first 10 calls are `True` and the 11th is `False`.
  - `test_allowed_again_after_a_minute`: after the 11th is refused, advance the clock by 61 seconds. The next call is `True`, which also shows the refused call wasn't counted.
  - `test_daily_limit`: use `UsageLimits(messages_per_minute=1000)`, so only the daily limit applies. The 101st call within 24 hours is `False`. After advancing the clock by 86,401 seconds, calls are `True` again.
  - `test_keys_are_separate`: when key `"demo:1.1.1.1"` is used up, `"demo:2.2.2.2"` and `"other:1.1.1.1"` are still `True`.
  - `test_stale_keys_are_cleared`: use `max_keys=2` and three keys. After advancing the clock by more than a day and calling a fourth key, the limiter holds at most 2 keys. Add a small `__len__` method so the test can check this.

  In `test_api.py`:
  - `test_chat_returns_429_after_the_limit`: send 11 posts with `create_app(rate_limiter=RateLimiter(clock=fake))`. The 11th returns 429.
  - `test_429_has_cors_headers`: send `Origin: http://localhost:5173` on the 11th post. The response should include `access-control-allow-origin`.
- [ ] **Step 2:** Run `uv run pytest -q`. The new tests should fail.
- [ ] **Step 3:** Implement `RateLimiter`. Each key gets a `deque` of the times its allowed calls happened. On every `allow` call, drop times older than 24 hours, then refuse if the last 60 seconds already hold `messages_per_minute` or the deque holds `messages_per_day`. Record the time only when the call is allowed. Keep the keys in an `OrderedDict` with the most recently used last. When there are more than `max_keys`, first remove keys whose deques are empty, then remove the oldest.

  In `app.py`, the chat route takes `request: Request`. After `get_chat`, it builds the key as `f"{body.retailer}:{request.client.host if request.client else 'unknown'}"`. If the call isn't allowed, it raises `HTTPException(429, "Too many messages")`. The limiter is created once per `create_app` call.
- [ ] **Step 4:** Run `uv run pytest -q`, `uv run ruff check .`, `uv run mypy` and `uv run lint-imports`. All should pass.
- [ ] **Step 5: Commit**: `feat(server): rate limit chat messages per visitor`

### Task 5: Widget message for 429

**Files:**
- Modify: `widget/src/ui/App.tsx` (the `catch` in `send`)
- Test: `widget/src/ui/App.test.tsx`

**Interfaces:**
- Consumes: `ApiError` with `status`, already in `widget/src/api/client.ts`.

- [ ] **Step 1: Write the failing test** `it('asks the shopper to slow down on 429', ...)`. Use `fakeApi({ sendMessage: vi.fn().mockRejectedValue(new ApiError(429)) })` and `openAndSend('ring')`. Then expect `await screen.findByText("You're sending messages quickly. Please wait a moment and try again.")`.
- [ ] **Step 2:** Run `npm test`. The new test should fail.
- [ ] **Step 3:** In the `catch`, show the 429 text when `error instanceof ApiError && error.status === 429`, and the existing message otherwise.
- [ ] **Step 4:** Run `npm test`, `npm run lint` and `npm run typecheck`. All should pass.
- [ ] **Step 5: Commit**: `feat(widget): tell shoppers to slow down when rate limited`

### Task 6: Final check

- [ ] Run all the server checks (`uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy`, `uv run lint-imports`) and all the widget checks (`npm test`, `npm run lint`, `npm run typecheck`, `npm run build`). Everything should be green.
- [ ] Run `git diff chore/1-project-foundation --stat` and check that the code and tests come to about 400 lines or less. If not, stop and raise it, because the spec says the brief (Task 3) would split out.
- [ ] Manual check: run the server and the widget as described in the README. Send 11 messages quickly and the 11th should show the slow-down message.
