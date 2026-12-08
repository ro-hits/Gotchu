import { useEffect, useRef, useState } from 'preact/hooks';
import { ApiError, type ApiClient, type Product, type RetailerInfo } from '../api/client';
import type { HostActions } from '../host';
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

function readConversationId(retailer: string): string | null {
  try {
    return sessionStorage.getItem(`${STORAGE_KEY}:${retailer}`);
  } catch {
    return null;
  }
}

function writeConversationId(retailer: string, id: string): void {
  try {
    sessionStorage.setItem(`${STORAGE_KEY}:${retailer}`, id);
  } catch {
    // Storage can be blocked. The chat still works, it just won't survive a reload.
  }
}

export function App({ retailer, api, host }: Props) {
  const [open, setOpen] = useState(false);
  const [info, setInfo] = useState<RetailerInfo | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState('');
  const [sending, setSending] = useState(false);
  const [cartCount, setCartCount] = useState(0);
  const conversationId = useRef<string | null>(readConversationId(retailer));
  const nextId = useRef(1);
  const listRef = useRef<HTMLOListElement>(null);

  useEffect(() => {
    api.getRetailer(retailer).then(setInfo, () => setInfo(null));
  }, [api, retailer]);

  useEffect(() => {
    listRef.current?.lastElementChild?.scrollIntoView?.({ block: 'end' });
  }, [messages]);

  function push(from: Message['from'], text: string, products: Product[] = []) {
    const message = { id: nextId.current++, from, text, products };
    setMessages((current) => [...current, message]);
  }

  async function send(event: Event) {
    event.preventDefault();
    const text = draft.trim();
    if (!text || sending) return;

    push('shopper', text);
    setDraft('');
    setSending(true);
    try {
      const reply = await api.sendMessage({
        retailer,
        conversationId: conversationId.current,
        message: text,
      });
      conversationId.current = reply.conversationId;
      writeConversationId(retailer, reply.conversationId);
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
    ? { '--gotchu-primary': info.colors.primary, '--gotchu-on-primary': info.colors.onPrimary }
    : undefined;

  if (!open) {
    return (
      <div class="gotchu" style={style}>
        <button type="button" class="launcher" onClick={() => setOpen(true)}>
          Need help shopping?
        </button>
      </div>
    );
  }

  return (
    <div class="gotchu" style={style}>
      <section class="panel" role="dialog" aria-label="Shopping assistant">
        <header class="panel-header">
          <span>{info?.name ?? 'Shopping assistant'}</span>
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
            <li class="message assistant typing">
              <p>Looking…</p>
            </li>
          )}
        </ol>

        <form class="composer" onSubmit={send}>
          <input
            type="text"
            value={draft}
            onInput={(e) => setDraft(e.currentTarget.value)}
            placeholder="Try “ring under 200”"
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
