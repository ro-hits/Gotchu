# Gotchu: concierge look for the widget and demo store

Date: 2026-12-09

## Why

The widget looks generic: purple, the system font, plain bubbles and a ◆ where product photos should be. The demo store is a nearly blank page. Neither shows off what Gotchu does. We compared three directions in the browser and picked "Concierge": an assistant with a name and a face, tappable suggestions, and big photo cards.

## Goals

- The widget feels warm and alive, like a shop assistant rather than a support chat.
- Shoppers never face an empty text box: suggestions get them started.
- Products are shown as large pictures, not a text list.
- The demo store looks like a believable little jewelry shop.
- The loading line says "Doing some magic for you…".

## Not doing

- Shop-supplied avatar images, dark mode, custom fonts or full theme overrides.
- Any change to how the AI or the chat API works.
- A separate mobile layout. The panel already fits small screens.

## Must not happen

- A store that sets none of the new settings gets a broken or half-filled widget.
- The nudge bubble nags: it must show at most once per visit and stay closed once closed.
- Purple anywhere by default.

## Approaches we considered

- **Chosen: build on the existing widget, with new per-store settings.** The new pieces are styled in the existing files. The name, nudge, suggestions and accent color come from each store's YAML, because Gotchu runs in many stores and "Gem" only suits a jewelry shop.
- Putting "Gem" and the suggestions in the widget code: quicker, but every store would get a jewelry assistant.
- A full theme system that lets stores supply their own styles: much more than this needs.

## The widget

**Launcher.** A 56px round button with a gold ✦, replacing the "Need help shopping?" pill. Its label for screen readers is "Chat with {name}", or "Open shopping assistant" when the store has no name set.

**Nudge.** If the store sets `nudge`, a small speech bubble with that text appears next to the launcher 4 seconds after the page loads. Clicking it opens the chat. It has a small × that hides it. Opening the chat or closing the nudge hides it for the rest of the visit, saved in `sessionStorage` per store, the same way the conversation id is.

**Header.** Dark, using the store's primary color. It shows:

- a round gold avatar with ✦
- the title: "{name} · {store name}" when a name is set, otherwise the store name
- a line under the title with a small green dot and "here to help"
- the existing checkout button and close button

**Messages.**

- The panel background is warm cream.
- Assistant bubbles are white, with a square top-left corner.
- Shopper bubbles use the primary color, with a square top-right corner.

**Suggestions.** If the store sets `suggestions`, they appear as small outlined buttons under the greeting. Tapping one sends its text as the shopper's message, exactly as if it had been typed. They're shown only until the first message is sent.

**While waiting.** The assistant's bubble reads "Doing some magic for you…" with three ✦ that twinkle one after another. It is announced politely to screen readers.

**Products.**

- Products appear as a row of cards that scrolls sideways, with snap scrolling.
- Each card is about 140px wide, with the picture on top (4:3), then the name, the price in the accent color, and "Add to cart".
- When there's no picture, a soft gold placeholder with ◆ is shown.

**Composer.** The placeholder is "Ask {name} anything…", or "Ask me anything…" when there's no name. The Send button uses the accent color.

**Look.**

- One typeface: the system UI font, as now.
- Gold accents come from the accent color.
- Animations (the twinkle and the nudge fading in) are switched off when the shopper's device asks for reduced motion.

## New store settings

All are optional. A store that sets none of them gets a plain assistant: no name, no nudge, no suggestions, and the default colors.

```yaml
assistant_name: Gem            # up to 30 characters
nudge: Looking for a gift?     # up to 60 characters
suggestions:                   # up to 4, each up to 40 characters
  - Gift under $100
  - Engagement rings
  - Something for mom
colors:
  primary: "#2a2420"
  on_primary: "#fbf6ec"
  accent: "#b58a3c"            # new
```

- The server checks the limits when it loads the YAML and stops with a clear message naming the store and the setting.
- `GET /api/v1/retailers/{id}` returns `assistant_name`, `nudge`, `suggestions` and `colors.accent`.
- The default colors change from purple to ink (`#2a2420`), cream text (`#fbf6ec`) and gold (`#b58a3c`).
- `demo.yaml` sets Gem, the nudge above, three suggestions and these colors.

## Product pictures

- **The drawings.** There are four simple drawings, one each for ring, necklace, earrings and bracelet, in gold line on cream. Each product's stone color is set from its gemstone: amethyst purple, topaz blue, garnet red, pearl white, and so on.
- **The files.** That makes 20 small SVG files in `widget/demo/images/`, named after the product id, for example `ring-002.svg`.
- **The catalog.** Each product in `demo_catalog.json` gains an `image` path such as `/demo/images/ring-002.svg`, and the demo store passes it on as the product's `image_url`.
- **A limit.** These paths only work on the demo page, which is all they're for.

## The demo store page

`widget/demo/index.html` becomes a small jewelry shop. It keeps its own serif look, because it plays a store that isn't Gotchu.

- **Header:** the "Demo Jewelry" wordmark, links for Rings, Necklaces, Earrings and Bracelets, and the cart count.
- **Banner:** "Fine jewelry, gently priced", one line of text and a large drawing.
- **Products:** a grid of eight featured products with the same pictures, names and prices. It's plain HTML, not wired to the API.
- **Hint:** a short line telling the visitor to ask Gem in the corner.
- **Footer:** a simple footer.
- **Kept:** the existing cart count and checkout note.

## Done when

1. Tests cover:
   - parsing the new settings and their limits
   - the API returning them
   - tapping a suggestion sends it
   - suggestions disappear after the first message
   - the nudge appears, opens the chat, and stays closed once closed
   - the waiting line reads "Doing some magic for you…"
   - the launcher's label
   - a store with no new settings still works
2. All server and widget checks pass.
3. You've seen the finished widget and demo page in the browser and are happy with them.

## Left to the builder

The exact spacing, shadow and animation timing, and the shapes of the four drawings, within the look above.
