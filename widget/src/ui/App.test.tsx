import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/preact';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError, type ApiClient, type Product } from '../api/client';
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

function fakeApi(overrides: Partial<ApiClient> = {}): ApiClient {
  return {
    getRetailer: vi.fn().mockResolvedValue({
      id: 'demo',
      name: 'Demo Jewelry',
      currency: 'USD',
      greeting: 'Hi there!',
      colors: { primary: '#123456', onPrimary: '#ffffff' },
    }),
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

async function openAndSend(text: string) {
  fireEvent.click(screen.getByRole('button', { name: 'Need help shopping?' }));
  await screen.findByText('Hi there!');
  fireEvent.input(screen.getByLabelText('Message'), { target: { value: text } });
  fireEvent.click(screen.getByRole('button', { name: 'Send' }));
}

afterEach(() => {
  cleanup();
  sessionStorage.clear();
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
});

describe('safeUrl', () => {
  it('blocks script links', () => {
    expect(safeUrl('javascript:alert(1)')).toBeNull();
    expect(safeUrl('https://example.com/a')).toBe('https://example.com/a');
    expect(safeUrl('#product-1')).toMatch(/#product-1$/);
    expect(safeUrl(null)).toBeNull();
  });
});
