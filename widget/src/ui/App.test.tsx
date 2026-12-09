import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/preact';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError, type ApiClient, type Product, type RetailerInfo } from '../api/client';
import type { HostActions } from '../host';
import { App } from './App';
import { safeUrl } from './format';

const ring: Product = {
  id: 'ring-001',
  name: 'Sterling Silver Stacking Band',
  priceCents: 4900,
  currency: 'USD',
  imageUrl: null,
  productUrl: '#product-ring-001',
};

function retailerInfo(overrides: Partial<RetailerInfo> = {}): RetailerInfo {
  return {
    id: 'demo',
    name: 'Demo Jewelry',
    currency: 'USD',
    greeting: 'Hi there!',
    assistantName: 'Gem',
    nudge: 'Looking for a gift?',
    suggestions: ['Gift under $100', 'Engagement rings'],
    colors: { primary: '#123456', onPrimary: '#ffffff', accent: '#abcdef' },
    ...overrides,
  };
}

function fakeApi(overrides: Partial<ApiClient> = {}): ApiClient {
  return {
    getRetailer: vi.fn().mockResolvedValue(retailerInfo()),
    sendMessage: vi.fn().mockResolvedValue({
      conversationId: 'conv-1',
      message: 'Here are 1 rings under $200.',
      products: [ring],
    }),
    ...overrides,
  };
}

function fakeHost(): HostActions & { count: number } {
  const host = {
    count: 0,
    addToCart: vi.fn(async () => {
      host.count += 1;
    }),
    getCartCount: vi.fn(async () => host.count),
    goToCheckout: vi.fn(),
  };
  return host;
}

async function openChat() {
  fireEvent.click(await screen.findByRole('button', { name: 'Chat with Gem' }));
  await screen.findByText('Hi there!');
}

async function openAndSend(text: string) {
  await openChat();
  fireEvent.input(screen.getByLabelText('Message'), { target: { value: text } });
  fireEvent.click(screen.getByRole('button', { name: 'Send' }));
}

function neverResolves() {
  return new Promise<never>(() => {});
}

async function advance(ms: number) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

afterEach(() => {
  cleanup();
  sessionStorage.clear();
  vi.useRealTimers();
});

describe('App', () => {
  it('shows products for a message and adds one to the cart', async () => {
    const api = fakeApi();
    const host = fakeHost();
    render(<App retailer="demo" api={api} host={host} />);

    await openAndSend('ring under 200');

    expect(await screen.findByText('Sterling Silver Stacking Band')).toBeTruthy();
    expect(screen.getByText('$49.00')).toBeTruthy();
    expect(api.sendMessage).toHaveBeenCalledWith({
      retailer: 'demo',
      conversationId: null,
      message: 'ring under 200',
    });

    fireEvent.click(screen.getByRole('button', { name: 'Add to cart' }));

    expect(await screen.findByRole('button', { name: 'Added ✓' })).toBeTruthy();
    expect(host.addToCart).toHaveBeenCalledWith(ring);
    fireEvent.click(await screen.findByRole('button', { name: 'Checkout (1)' }));
    expect(host.goToCheckout).toHaveBeenCalledOnce();
  });

  it("applies the store's colors", async () => {
    const { container } = render(<App retailer="demo" api={fakeApi()} host={null} />);

    await waitFor(() => {
      const root = container.querySelector<HTMLElement>('.gotchu');
      expect(root?.style.getPropertyValue('--gotchu-primary')).toBe('#123456');
      expect(root?.style.getPropertyValue('--gotchu-accent')).toBe('#abcdef');
    });
  });

  it('reuses the conversation id on the next message', async () => {
    const api = fakeApi();
    render(<App retailer="demo" api={api} host={null} />);

    await openAndSend('ring under 200');
    await screen.findByText('Sterling Silver Stacking Band');
    fireEvent.input(screen.getByLabelText('Message'), { target: { value: 'cheaper' } });
    fireEvent.click(screen.getByRole('button', { name: 'Send' }));

    await waitFor(() => expect(api.sendMessage).toHaveBeenCalledTimes(2));
    expect(vi.mocked(api.sendMessage).mock.calls[1][0].conversationId).toBe('conv-1');
  });

  it('hides add to cart when there is no host for the store', async () => {
    render(<App retailer="other" api={fakeApi()} host={null} />);

    await openAndSend('ring under 200');

    await screen.findByText('Sterling Silver Stacking Band');
    expect(screen.queryByRole('button', { name: 'Add to cart' })).toBeNull();
  });

  it('shows a friendly message when the server fails', async () => {
    const api = fakeApi({ sendMessage: vi.fn().mockRejectedValue(new Error('down')) });
    render(<App retailer="demo" api={api} host={null} />);

    await openAndSend('ring under 200');

    expect(await screen.findByText(/couldn't reach the store/)).toBeTruthy();
  });

  it('asks the shopper to slow down on 429', async () => {
    const api = fakeApi({ sendMessage: vi.fn().mockRejectedValue(new ApiError(429)) });
    render(<App retailer="demo" api={api} host={null} />);

    await openAndSend('ring');

    expect(
      await screen.findByText(
        "You're sending messages quickly. Please wait a moment and try again.",
      ),
    ).toBeTruthy();
  });

  it('shows the magic line while waiting', async () => {
    const api = fakeApi({ sendMessage: vi.fn(neverResolves) });
    render(<App retailer="demo" api={api} host={null} />);

    await openAndSend('ring');

    expect(await screen.findByText('Doing some magic for you…')).toBeTruthy();
    expect(screen.getByRole('status')).toBeTruthy();
  });

  it('header names the assistant and the store', async () => {
    render(<App retailer="demo" api={fakeApi()} host={null} />);

    await openChat();

    expect(screen.getByText('Gem · Demo Jewelry')).toBeTruthy();
    expect(screen.getByText('here to help')).toBeTruthy();
    expect(screen.getByPlaceholderText('Ask Gem anything…')).toBeTruthy();
  });

  it('tapping a suggestion sends it', async () => {
    const api = fakeApi();
    render(<App retailer="demo" api={api} host={null} />);

    await openChat();
    fireEvent.click(screen.getByRole('button', { name: 'Gift under $100' }));

    expect(api.sendMessage).toHaveBeenCalledWith({
      retailer: 'demo',
      conversationId: null,
      message: 'Gift under $100',
    });
    expect(screen.getByText('Gift under $100', { selector: '.shopper p' })).toBeTruthy();
  });

  it('suggestions disappear after the first message', async () => {
    render(<App retailer="demo" api={fakeApi()} host={null} />);

    await openAndSend('ring under 200');

    await screen.findByText('Sterling Silver Stacking Band');
    expect(screen.queryByRole('button', { name: 'Engagement rings' })).toBeNull();
  });

  it('suggestions are gone while a reply is pending', async () => {
    const api = fakeApi({ sendMessage: vi.fn(neverResolves) });
    render(<App retailer="demo" api={api} host={null} />);

    await openChat();
    fireEvent.click(screen.getByRole('button', { name: 'Gift under $100' }));

    expect(await screen.findByText('Doing some magic for you…')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Engagement rings' })).toBeNull();
    expect(api.sendMessage).toHaveBeenCalledOnce();
  });

  it('skips blank and repeated suggestions', async () => {
    const api = fakeApi({
      getRetailer: vi
        .fn()
        .mockResolvedValue(
          retailerInfo({ suggestions: ['Gift under $100', ' ', 'Gift under $100'] }),
        ),
    });
    const { container } = render(<App retailer="demo" api={api} host={null} />);

    await openChat();

    expect(container.querySelectorAll('.suggestions button')).toHaveLength(1);
  });

  it('shows the nudge after 4 seconds and opens the chat from it', async () => {
    vi.useFakeTimers();
    render(<App retailer="demo" api={fakeApi()} host={null} />);

    await advance(3999);
    expect(screen.queryByText('Looking for a gift?')).toBeNull();

    await advance(1);
    fireEvent.click(screen.getByText('Looking for a gift?'));

    expect(screen.getByText('Hi there!')).toBeTruthy();
    expect(screen.queryByText('Looking for a gift?')).toBeNull();
  });

  it('nudge stays closed for the visit', async () => {
    vi.useFakeTimers();
    const { unmount } = render(<App retailer="demo" api={fakeApi()} host={null} />);

    await advance(4000);
    fireEvent.click(screen.getByRole('button', { name: 'Hide message' }));
    expect(screen.queryByText('Looking for a gift?')).toBeNull();
    expect(sessionStorage.getItem('gotchu:nudge-dismissed:demo')).toBe('1');
    unmount();

    render(<App retailer="demo" api={fakeApi()} host={null} />);
    await advance(4000);

    expect(screen.queryByText('Looking for a gift?')).toBeNull();
  });

  it('never shows the nudge once the shopper has opened the chat', async () => {
    vi.useFakeTimers();
    const { unmount } = render(<App retailer="demo" api={fakeApi()} host={null} />);

    await advance(100);
    fireEvent.click(screen.getByRole('button', { name: 'Chat with Gem' }));
    fireEvent.click(screen.getByRole('button', { name: 'Close' }));
    await advance(4000);
    expect(screen.queryByText('Looking for a gift?')).toBeNull();
    unmount();

    render(<App retailer="demo" api={fakeApi()} host={null} />);
    await advance(4000);

    expect(screen.queryByText('Looking for a gift?')).toBeNull();
  });

  it('works for a store with no concierge settings', async () => {
    vi.useFakeTimers();
    const api = fakeApi({
      getRetailer: vi
        .fn()
        .mockResolvedValue(retailerInfo({ assistantName: '', nudge: '', suggestions: [] })),
    });
    const { container } = render(<App retailer="demo" api={api} host={null} />);

    await advance(4000);
    const root = container.querySelector<HTMLElement>('.gotchu');
    expect(root?.style.getPropertyValue('--gotchu-primary')).toBe('#123456');
    expect(screen.queryByRole('button', { name: 'Hide message' })).toBeNull();

    fireEvent.click(screen.getByRole('button', { name: 'Open shopping assistant' }));

    expect(screen.getByText('Demo Jewelry')).toBeTruthy();
    expect(screen.getByPlaceholderText('Ask me anything…')).toBeTruthy();
    expect(container.querySelector('.suggestions')).toBeNull();
  });
});

describe('safeUrl', () => {
  it('blocks script links', () => {
    expect(safeUrl('javascript:alert(1)')).toBeNull();
    expect(safeUrl('https://example.com/a')).toBe('https://example.com/a');
    expect(safeUrl('#product-1')).toMatch(/#product-1$/);
    expect(safeUrl(null)).toBeNull();
  });
});
