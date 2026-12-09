# Concierge widget implementation plan

> For agentic workers: use superpowers:subagent-driven-development or superpowers:executing-plans to work through this plan task by task. Steps use checkboxes (`- [ ]`).

**Goal:** Give the widget the "Concierge" look and give the demo store a real shop page, as described in `docs/concierge-widget.md`.

**Architecture:**
- **Server.** Four optional store settings (`assistant_name`, `nudge`, `suggestions`, `colors.accent`) are parsed from YAML and returned by `GET /api/v1/retailers/{id}`. The default colors change to ink and gold.
- **Widget.** The widget reads those settings and adds the round launcher, nudge, avatar header, suggestions, the sparkle waiting line and a sideways product row.
- **Demo.** The demo catalog points each product at a drawn SVG in `widget/demo/images/`, and `widget/demo/index.html` becomes a small shop page.

**Tech stack:** Python 3.13, FastAPI, pytest; TypeScript, Preact, Vitest with Testing Library, plain CSS in Shadow DOM.

**Spec:** `docs/concierge-widget.md`

Run server commands from `server/` and widget commands from `widget/`, in PowerShell.

## Global constraints

- **Exact copy:**
  - waiting line: `Doing some magic for you…` (with the single `…` character)
  - header status: `here to help`
  - composer placeholder: `Ask {name} anything…`, or `Ask me anything…` when there's no name
  - launcher label: `Chat with {name}`, or `Open shopping assistant` when there's no name
  - header title: `{name} · {store name}` when a name is set, otherwise the store name
- **New YAML settings** are all optional:
  - `assistant_name`: up to 30 characters, default `""`
  - `nudge`: up to 60 characters, default `""`
  - `suggestions`: a list of up to 4 items, each up to 40 characters, default empty
  - `colors.accent`
- **Default colors:** `primary: "#2a2420"`, `on_primary: "#fbf6ec"`, `accent: "#b58a3c"`. No purple anywhere by default.
- **The nudge:**
  - It shows 4 seconds after load, at most once per visit.
  - It is hidden for the visit once it's closed or the chat is opened, recorded in `sessionStorage` key `gotchu:nudge-dismissed:{retailer}`.
- **Styling:** one typeface (the existing system UI stack). Animations are off under `prefers-reduced-motion: reduce`.
- **Product pictures:** `widget/demo/images/{product id}.svg`, referenced as `/demo/images/{product id}.svg`, with a 4:3 viewBox.
- **Process:** no new npm or Python packages. All existing checks must pass: pytest, ruff, `ruff format --check`, mypy, lint-imports, and the widget's `npm test`, `npm run lint`, `npm run typecheck` and `npm run build`.

## Review focus

1. **A store that sets none of the new settings.** It shows no name, no nudge and no suggestions, and the fallback copy is used (Task 2 test `works for a store with no concierge settings`).
2. **Tapping a suggestion while a reply is pending.** Suggestions are gone while a reply is pending and after the first message (Task 2 tests).
3. **A nudge already closed earlier in the visit.** A fresh mount of the widget doesn't show it again (Task 2 test `nudge stays closed for the visit`).
4. **YAML suggestions that aren't text,** like `- 100`. They're turned into strings, and then the length limit is checked (Task 1 test `test_suggestions_are_text`).
5. **Long product names in the narrow cards.** They wrap to at most two lines with an ellipsis. This is CSS only, so the reviewer checks it in the final browser look (Task 4).

---

### Task 1: Server settings and default colors

**Files:**
- Modify: `server/src/gotchu/core/models.py` (`Colors`, `RetailerConfig`), `server/src/gotchu/adapters/retailer_config.py`, `server/src/gotchu/api/schemas.py` (`ColorsOut`, `RetailerOut`), `server/retailers/demo.yaml`
- Test: `server/tests/test_adapters.py`, `server/tests/test_api.py`

**Interfaces:**
- Produces:
  - `Colors.accent: str = "#b58a3c"`, with the new defaults `primary="#2a2420"` and `on_primary="#fbf6ec"`.
  - `RetailerConfig.assistant_name: str = ""`, `nudge: str = ""` and `suggestions: tuple[str, ...] = ()`.
  - The API JSON gains top-level `assistant_name`, `nudge` and `suggestions` (a list), plus `colors.accent`.

- [ ] **Step 1: Write the failing tests.**
  - In `test_adapters.py`:
    - `test_concierge_settings_are_read`: a dict with `assistant_name: "Gem"`, `nudge: "Hi"`, `suggestions: ["A", "B"]` and `colors: {accent: "#000000"}` parses to those values, with suggestions as `("A", "B")`.
    - `test_concierge_settings_default_to_empty`: a minimal dict gives `""`, `""` and `()`, and `Colors()` equals `Colors("#2a2420", "#fbf6ec", "#b58a3c")`.
    - Parametrize `test_concierge_limits` over a 31-character name, a 61-character nudge, 5 suggestions and a 41-character suggestion. Each raises `ValueError`, with the store id and the setting name in the message.
    - `test_suggestions_are_text`: `suggestions: [100]` gives `("100",)`.
    - `suggestions: "x"` raises `"must be a list"`, through the existing `_list_setting`.
  - In `test_api.py`, extend `test_retailer_info`: the body has `assistant_name == "Gem"`, a non-empty `nudge`, 3 `suggestions`, and `colors == {"primary": "#2a2420", "on_primary": "#fbf6ec", "accent": "#b58a3c"}`. This needs the demo.yaml change in Step 3.
- [ ] **Step 2:** Run `uv run pytest -q`. The new tests should fail.
- [ ] **Step 3: Implement.**
  - Add the fields and defaults.
  - In `parse_retailer`, read the three settings. `_text_setting(retailer_id, data, key, max_len) -> str` strips and checks the length. Suggestions go through `_list_setting`, then `str()`, then a check for at most 4 items of at most 40 characters each.
  - Error format: `f"{retailer_id}: {key} must be at most {n} characters"` and `f"{retailer_id}: suggestions must have at most 4 items"`.
  - Extend `ColorsOut` and `RetailerOut`.
  - In `demo.yaml`:
    - `assistant_name: Gem`
    - `nudge: Looking for a gift?`
    - `suggestions: [Gift under $100, Engagement rings, Something for mom]`
    - the three default colors written out under `colors:`
- [ ] **Step 4:** Run `uv run pytest -q`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy` and `uv run lint-imports`. All should pass.
- [ ] **Step 5: Commit**: `feat(server): add concierge store settings and ink-and-gold defaults`

### Task 2: Concierge widget

**Files:**
- Modify: `widget/src/api/client.ts`, `widget/src/ui/App.tsx`, `widget/src/ui/ProductCard.tsx`, `widget/src/ui/styles.css`
- Test: `widget/src/api/client.test.ts`, `widget/src/ui/App.test.tsx`

**Interfaces:**
- Consumes: the API fields from Task 1.
- Produces: `RetailerInfo` gains `assistantName: string`, `nudge: string`, `suggestions: string[]` and `colors.accent: string`. Missing fields from an older server map to `''`, `''`, `[]` and `'#b58a3c'`.

- [ ] **Step 1: Write the failing tests.**
  - **`client.test.ts`:**
    - `getRetailer` maps `assistant_name`, `nudge`, `suggestions` and `colors.accent`.
    - A DTO without them gives the defaults above.
  - **`App.test.tsx`:**
    - `fakeApi`'s default retailer gains `assistantName: 'Gem'`, `nudge: 'Looking for a gift?'`, `suggestions: ['Gift under $100', 'Engagement rings']` and an `accent`.
    - `openAndSend` opens the launcher by its name, `Chat with Gem`.
    - The existing tests keep passing.
  - **New tests:**
    - `shows the magic line while waiting`: with a `sendMessage` that never resolves, the text `Doing some magic for you…` is shown.
    - `header names the assistant and the store`: the text `Gem · Demo Jewelry` and `here to help` are shown.
    - `tapping a suggestion sends it`: clicking the `Gift under $100` button calls `sendMessage` with `message: 'Gift under $100'`. The shopper bubble shows it.
    - `suggestions disappear after the first message`: after a reply, no `Engagement rings` button is shown.
    - `suggestions are gone while a reply is pending`.
    - `shows the nudge after 4 seconds and opens the chat from it`: use fake timers. Before 4000 ms there's no `Looking for a gift?`. After it, the text is shown, and clicking it shows the greeting.
    - `nudge stays closed for the visit`: close it with the button named `Hide message`, unmount, mount again, advance 4000 ms, and the nudge is not shown.
    - `works for a store with no concierge settings`: with `assistantName: ''`, `nudge: ''` and `suggestions: []`:
      - the launcher is named `Open shopping assistant`
      - the header shows `Demo Jewelry`
      - the placeholder is `Ask me anything…`
      - no nudge appears after 4000 ms
- [ ] **Step 2:** Run `npm test`. The new tests should fail.
- [ ] **Step 3: Implement.**
  - **`client.ts`:** the mapping and defaults.
  - **`App.tsx`:**
    - Split `send(event)` so that typing and suggestions both use `sendText(text: string)`.
    - Add `NUDGE_DELAY_MS = 4000`, with nudge state backed by the session key.
    - The launcher is a round button with a ✦ and the aria-label above.
    - The nudge is a bubble button that opens the chat, plus a small `Hide message` button.
    - The header has an avatar, the title, a status line with a dot, and the existing checkout and close buttons.
    - Suggestions are a row of buttons under the greeting. They show only while `messages.length === 0` and are gone while `sending`.
    - The waiting bubble is `role="status"`, with three `<span class="spark">✦</span>` marked `aria-hidden` and the copy.
    - The placeholder follows the constraints.
    - Set `--gotchu-accent` alongside the existing two CSS variables.
  - **`ProductCard.tsx`:** the picture on top in a 4:3 frame, then the name, the price and Add.
  - **`styles.css`:** restyle to the spec.
    - cream panel `#faf6ef`, white assistant bubbles, shopper bubbles in the primary color
    - square inner corners on the bubbles
    - outlined suggestion buttons in the accent color
    - `.cards` as a horizontal flex row with `overflow-x: auto` and `scroll-snap-type: x mandatory`, cards about 140px
    - names clamped to two lines
    - price and Send in the accent color
    - nudge fade-in and sparkle twinkle keyframes
    - a `@media (prefers-reduced-motion: reduce)` block that turns the animations off
    - no purple values left
- [ ] **Step 4:** Run `npm test`, `npm run lint`, `npm run typecheck` and `npm run build`. All should pass.
- [ ] **Step 5: Commit**: `feat(widget): concierge look with suggestions, nudge and photo cards`

### Task 3: Product pictures and demo shop page

**Files:**
- Create: `widget/demo/images/*.svg` (20 files, one per id in `server/src/gotchu/adapters/demo_catalog.json`)
- Modify: `server/src/gotchu/adapters/demo_catalog.json` (add `"image"`), `server/src/gotchu/adapters/demo_store.py` (set `image_url`), `widget/demo/index.html`
- Test: `server/tests/test_adapters.py`

**Interfaces:**
- Produces: every demo `Product.image_url == f"/demo/images/{id}.svg"`.

- [ ] **Step 1: Write the failing test.** `test_demo_products_have_pictures`: for every product from `load_demo_products()`:
  - `image_url == f"/demo/images/{p.id}.svg"`
  - the file `Path(__file__).resolve().parents[2] / "widget" / "demo" / "images" / f"{p.id}.svg"` exists
- [ ] **Step 2:** Run `uv run pytest tests/test_adapters.py -q`. The new test should fail.
- [ ] **Step 3: Make the pictures.**
  - **Drawings:** four simple drawings, one per category (ring, necklace, earrings, bracelet).
  - **Format:** each SVG is `viewBox="0 0 400 300"` with a cream background `#f6efe2` and gold line work `#b58a3c`, about 3 px strokes. The stone is filled with the product's gem color.
  - **Gem colors:**
    - silver, no stone: `#c9ccd1`
    - amethyst `#9b6bc4`
    - blue topaz `#4fa3d9`
    - garnet `#8e1f2f`
    - tanzanite `#5b5bb8`
    - lab diamond `#e8f1f8`
    - pearl `#f4efe6` with a grey outline
    - citrine `#e8a93a`
    - peridot `#9cc23d`
    - emerald `#1f8a5b`
    - sapphire `#1f4fa8`
    - opal `#dfe9f0`
    - morganite `#f0b3a8`
    - ruby `#c8243c`
    - multi-gem: several of these colors
    - aquamarine `#7fd1d6`
    - gold link and gold rope: no stone, gold only
  - **Size:** keep each file under 2 KB.
  - **Tools:** a throwaway generator script is fine, but commit only the SVGs.
- [ ] **Step 4: Point the catalog at them.**
  - Add `"image": "/demo/images/<id>.svg"` to each JSON item.
  - `load_demo_products` passes `image_url=item.get("image")`.
- [ ] **Step 5: Rewrite `widget/demo/index.html`** as a small jewelry shop.
  - **Keep:** its own serif look, the `#cart-count` span, the `#checkout-note` element, both `gotchu:` event listeners and the loader `<script type="module" src="/src/loader.ts" data-retailer="demo">`.
  - **Header:** the "Demo Jewelry" wordmark, links for Rings, Necklaces, Earrings and Bracelets (`href="#"`), and the cart count.
  - **Banner:** "Fine jewelry, gently priced", one line of text and a large picture (`/demo/images/neck-004.svg`).
  - **Featured grid:** eight static product tiles: ring-002, ring-003, neck-002, neck-004, ear-002, ear-003, brace-003 and brace-005. Each has its picture, name and price.
  - **Hint:** "Not sure where to start? Ask Gem in the corner."
  - **Footer:** a simple footer.
  - No purple.
- [ ] **Step 6:** Run `uv run pytest -q` plus the server checks, and `npm run build` in `widget/`. All should pass.
- [ ] **Step 7: Commit**: `feat(widget): drawn product pictures and a demo shop page`

### Task 4: Final check and look

- [ ] Run all server and widget checks.
- [ ] Make sure the server (port 8000) and `npm run dev` in `widget/` (port 5173) are running. Open `http://localhost:5173/demo/` and take screenshots of:
  - the page with the nudge
  - the open chat with suggestions
  - a reply with product cards
  - the waiting line
- [ ] If there is no screenshot tool available, ask the user to open the page and look for themselves. Either way, wait for their approval before finishing.
