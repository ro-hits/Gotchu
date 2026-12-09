# gotchu

Gotchu is a shopping assistant chatbot that a store adds to its site with one script tag. It helps shoppers find products within their budget, add them to the cart and get to checkout. JTV is the first store, but the code doesn't assume JTV.

Right now it runs end to end against a demo store, with Nemotron on OpenRouter as the AI. The design is in [docs/foundation.md](docs/foundation.md).

## Layout

- `server/` is the chat API: Python 3.13, FastAPI, uv. `core/` holds the business logic, `adapters/` has the demo store and the OpenRouter AI, `api/` has the routes, and `bootstrap.py` wires them together. `core/` must not import adapters, FastAPI or vendor SDKs, and `lint-imports` checks this.
- `server/retailers/` has one YAML config per store: name, colors, budget defaults, usage limits, assistant instructions, allowed origins, and the assistant's name, a nudge message and suggestion buttons. Quote colors in YAML, like `"#b58a3c"`.
- `widget/` is the embeddable chat widget: TypeScript and Preact, built into a single `dist/gotchu.js`. `widget/demo/index.html` is a fake store page for local testing.

## Setup

You need Git, Python 3.13, uv 0.10 or newer and Node 24 LTS. Clone outside OneDrive. The synced Desktop and Documents folders cause file lock errors.

```powershell
cd server; uv sync
cd ..\widget; npm install
```

Create a free key at openrouter.ai and put `OPENROUTER_API_KEY=<key>` in `server/.env`. The server won't start without it. A free key allows about 20 to 25 chat messages a day.

## Running it

Use two terminals.

```powershell
# Terminal 1
cd server
uv run fastapi dev src/gotchu/api/app.py

# Terminal 2
cd widget
npm run dev
```

Open http://localhost:5173/demo/, click the gold ✦ button in the corner (or the "Looking for a gift?" bubble), or tap a suggestion. Then type "ring under 200". Product cards come back, and clicking "Add to cart" bumps the cart count at the top of the page. The widget's dev server forwards `/api` calls to the Python server on port 8000.

## Commands

|            | Server (`cd server`)                            | Widget (`cd widget`) |
| ---------- | ----------------------------------------------- | -------------------- |
| Install    | `uv sync`                                       | `npm install`        |
| Run        | `uv run fastapi dev src/gotchu/api/app.py`      | `npm run dev`        |
| Test       | `uv run pytest`                                 | `npm test`           |
| Lint       | `uv run ruff check .` and `uv run lint-imports` | `npm run lint`       |
| Format     | `uv run ruff format .`                          | `npm run format`     |
| Type check | `uv run mypy`                                   | `npm run typecheck`  |
| Build      |                                                 | `npm run build`      |

CI runs all of these on every push and pull request.

## Embedding

```html
<script src="https://<cdn>/gotchu.js" data-retailer="demo" async></script>
```

The widget calls the API on the same origin it was loaded from. Add `data-api-base="https://<api host>"` if the API lives somewhere else, and list the store's site under `allowed_origins` in its YAML config.

## How we work

- Work starts as a GitHub Issue on the project board. The lead splits issues evenly at planning.
- Branch off `main` as `type/<issue>-<short-description>`, for example `feat/12-add-to-cart`. Types are feat, fix, chore, docs, refactor and test.
- Commits and PR titles use the same style, for example `feat(server): add budget filter to product search`. The PR title becomes the squash commit.
- Keep PRs small (under about 400 lines) and put `Closes #<issue>` in the description. Merging needs one approval and green CI. Squash-merge, then delete the branch.
- Don't push directly to `main`.
- Never commit `.env` files or API keys.
