import { useEffect, useRef, useState } from 'preact/hooks';
import { ApiError, type ApiClient, type Product, type RetailerInfo } from '../api/client';
import type { HostActions } from '../host';
import { Launcher } from './Launcher';
import { ProductCard } from './ProductCard';
import { readSession, writeSession } from './session';
import { TypedText } from './TypedText';
import { useNudge } from './useNudge';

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
  /** True while an assistant reply is still typing in. */
  typing: boolean;
}

const STORAGE_KEY = 'gotchu:conversation';

export function App({ retailer, api, host }: Props) {
  const [open, setOpen] = useState(false);
  const [info, setInfo] = useState<RetailerInfo | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState('');
  const [sending, setSending] = useState(false);
  const [cartCount, setCartCount] = useState(0);
  const conversationId = useRef<string | null>(readSession(`${STORAGE_KEY}:${retailer}`));
  const nextId = useRef(1);
  const listRef = useRef<HTMLOListElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const launcherRef = useRef<HTMLButtonElement>(null);
  const wasOpen = useRef(false);
  const name = info?.assistantName.trim() ?? '';
  const nudge = useNudge(retailer, info?.nudge.trim() ?? '');

  useEffect(() => {
    api.getRetailer(retailer).then(setInfo, () => setInfo(null));
  }, [api, retailer]);

  // Keep the keyboard where the shopper is: in the message box while the panel is open,
  // back on the launcher once it closes.
  useEffect(() => {
    if (open) inputRef.current?.focus();
    else if (wasOpen.current) launcherRef.current?.focus();
    wasOpen.current = open;
  }, [open]);

  function scrollToEnd() {
    listRef.current?.lastElementChild?.scrollIntoView?.({ block: 'end' });
  }

  useEffect(scrollToEnd, [messages]);

  function hideNudge() {
    nudge.hide();
    launcherRef.current?.focus();
  }

  function openChat() {
    nudge.hide();
    setOpen(true);
  }

  function push(from: Message['from'], text: string, products: Product[] = []) {
    const message = { id: nextId.current++, from, text, products, typing: from === 'assistant' };
    setMessages((current) => [...current, message]);
  }

  function finishTyping(id: number) {
    setMessages((current) => current.map((m) => (m.id === id ? { ...m, typing: false } : m)));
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

  const style = info
    ? {
        '--gotchu-primary': info.colors.primary,
        '--gotchu-on-primary': info.colors.onPrimary,
        '--gotchu-accent': info.colors.accent,
      }
    : undefined;

  if (!open) {
    return (
      <div class="gotchu" style={style}>
        <Launcher
          assistantName={name}
          nudge={nudge.visible ? (info?.nudge.trim() ?? null) : null}
          buttonRef={launcherRef}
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
      <section
        class="panel"
        role="dialog"
        aria-label={name ? `Chat with ${name}` : 'Shopping assistant'}
      >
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
                    <button
                      key={s}
                      type="button"
                      onClick={() => {
                        void sendText(s);
                        inputRef.current?.focus();
                      }}
                    >
                      {s}
                    </button>
                  ))}
                </div>
              )}
            </li>
          )}
          {messages.map((m) => (
            <li key={m.id} class={`message ${m.from}`}>
              {m.typing ? (
                <TypedText text={m.text} onGrow={scrollToEnd} onDone={() => finishTyping(m.id)} />
              ) : (
                <p>{m.text}</p>
              )}
              {!m.typing && m.products.length > 0 && (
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
            ref={inputRef}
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
