import { useEffect, useRef, useState } from 'preact/hooks';
import { ApiError, type ApiClient, type Product, type RetailerInfo } from '../api/client';
import type { HostActions } from '../host';
import { Launcher } from './Launcher';
import { ProductCard } from './ProductCard';

interface Props {
  retailer: string;
  api: ApiClient;
  host: HostActions | null;
}

interface Message {
  id: number;
  from: 'shopper' | 'assistant';
  text: string;
  products: Product[];
}

const STORAGE_KEY = 'gotchu:conversation';
const NUDGE_KEY = 'gotchu:nudge-dismissed';
const NUDGE_DELAY_MS = 4000;

function readSession(key: string): string | null {
  try {
    return sessionStorage.getItem(key);
  } catch {
    return null;
  }
}

function writeSession(key: string, value: string): void {
  try {
    sessionStorage.setItem(key, value);
  } catch {
    // Storage can be blocked. The widget still works, it just forgets on reload.
  }
}

export function App({ retailer, api, host }: Props) {
  const [open, setOpen] = useState(false);
  const [info, setInfo] = useState<RetailerInfo | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState('');
  const [sending, setSending] = useState(false);
  const [cartCount, setCartCount] = useState(0);
  const [nudgeDue, setNudgeDue] = useState(false);
  const [nudgeHidden, setNudgeHidden] = useState(
    () => readSession(`${NUDGE_KEY}:${retailer}`) !== null,
  );
  const conversationId = useRef<string | null>(readSession(`${STORAGE_KEY}:${retailer}`));
  const nextId = useRef(1);
  const listRef = useRef<HTMLOListElement>(null);

  useEffect(() => {
    api.getRetailer(retailer).then(setInfo, () => setInfo(null));
  }, [api, retailer]);

  useEffect(() => {
    if (nudgeHidden) return;
    const timer = setTimeout(() => setNudgeDue(true), NUDGE_DELAY_MS);
    return () => clearTimeout(timer);
  }, [nudgeHidden]);

  useEffect(() => {
    listRef.current?.lastElementChild?.scrollIntoView?.({ block: 'end' });
  }, [messages]);

  function hideNudge() {
    setNudgeHidden(true);
    writeSession(`${NUDGE_KEY}:${retailer}`, '1');
  }

  function openChat() {
    hideNudge();
    setOpen(true);
  }

  function push(from: Message['from'], text: string, products: Product[] = []) {
    const message = { id: nextId.current++, from, text, products };
    setMessages((current) => [...current, message]);
  }

  function submit(event: Event) {
    event.preventDefault();
    if (!draft.trim() || sending) return;
    setDraft('');
    void sendText(draft);
  }

  async function sendText(raw: string) {
    const text = raw.trim();
    if (!text || sending) return;

    push('shopper', text);
    setSending(true);
    try {
      const reply = await api.sendMessage({
        retailer,
        conversationId: conversationId.current,
        message: text,
      });
      conversationId.current = reply.conversationId;
      writeSession(`${STORAGE_KEY}:${retailer}`, reply.conversationId);
      push('assistant', reply.message, reply.products);
    } catch (error) {
      push(
        'assistant',
        error instanceof ApiError && error.status === 429
          ? "You're sending messages quickly. Please wait a moment and try again."
          : "Sorry, I couldn't reach the store just now. Please try again.",
      );
    } finally {
      setSending(false);
    }
  }

  async function addToCart(product: Product) {
    if (!host) return;
    await host.addToCart(product);
    setCartCount(await host.getCartCount());
  }

  const name = info?.assistantName.trim() ?? '';
  const style = info
    ? {
        '--gotchu-primary': info.colors.primary,
        '--gotchu-on-primary': info.colors.onPrimary,
        '--gotchu-accent': info.colors.accent,
      }
    : undefined;

  if (!open) {
    const nudge = info?.nudge.trim();
    return (
      <div class="gotchu" style={style}>
        <Launcher
          assistantName={name}
          nudge={nudgeDue && !nudgeHidden && nudge ? nudge : null}
          onOpen={openChat}
          onHideNudge={hideNudge}
        />
      </div>
    );
  }

  const storeName = info?.name ?? 'Shopping assistant';
  // Blank and repeated suggestions from the store's settings are dropped.
  const suggestions = [...new Set(info?.suggestions.map((s) => s.trim()).filter(Boolean))];

  return (
    <div class="gotchu" style={style}>
      <section class="panel" role="dialog" aria-label="Shopping assistant">
        <header class="panel-header">
          <span class="avatar" aria-hidden="true">
            ✦
          </span>
          <div class="panel-title">
            <span class="title">{name ? `${name} · ${storeName}` : storeName}</span>
            <span class="status">
              <span class="dot" aria-hidden="true" />
              here to help
            </span>
          </div>
          <div class="panel-actions">
            {host && cartCount > 0 && (
              <button type="button" class="checkout" onClick={() => host.goToCheckout()}>
                Checkout ({cartCount})
              </button>
            )}
            <button type="button" class="close" aria-label="Close" onClick={() => setOpen(false)}>
              ×
            </button>
          </div>
        </header>

        <ol class="messages" ref={listRef} aria-live="polite">
          {info && (
            <li class="message assistant">
              <p>{info.greeting}</p>
              {messages.length === 0 && suggestions.length > 0 && (
                <div class="suggestions">
                  {suggestions.map((s) => (
                    <button key={s} type="button" onClick={() => sendText(s)}>
                      {s}
                    </button>
                  ))}
                </div>
              )}
            </li>
          )}
          {messages.map((m) => (
            <li key={m.id} class={`message ${m.from}`}>
              <p>{m.text}</p>
              {m.products.length > 0 && (
                <ul class="cards">
                  {m.products.map((p) => (
                    <ProductCard key={p.id} product={p} onAddToCart={host ? addToCart : null} />
                  ))}
                </ul>
              )}
            </li>
          ))}
          {sending && (
            <li class="message assistant waiting">
              <p role="status">
                <span class="spark" aria-hidden="true">
                  ✦
                </span>
                <span class="spark" aria-hidden="true">
                  ✦
                </span>
                <span class="spark" aria-hidden="true">
                  ✦
                </span>
                <span class="waiting-text">Doing some magic for you…</span>
              </p>
            </li>
          )}
        </ol>

        <form class="composer" onSubmit={submit}>
          <input
            type="text"
            value={draft}
            onInput={(e) => setDraft(e.currentTarget.value)}
            placeholder={name ? `Ask ${name} anything…` : 'Ask me anything…'}
            aria-label="Message"
            maxLength={1000}
          />
          <button type="submit" disabled={sending || !draft.trim()}>
            Send
          </button>
        </form>
      </section>
    </div>
  );
}
