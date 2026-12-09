import { describe, expect, it, vi } from 'vitest';
import { ApiError, createApiClient } from './client';

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

describe('createApiClient', () => {
  it('sends a chat message and maps the reply', async () => {
    const fetchFn = vi.fn<typeof fetch>().mockResolvedValue(
      jsonResponse({
        conversation_id: 'abc',
        message: 'Here you go',
        products: [
          {
            id: 'ring-001',
            name: 'Band',
            price_cents: 4900,
            currency: 'USD',
            image_url: null,
            product_url: '#product-ring-001',
          },
        ],
      }),
    );
    const api = createApiClient('http://api.test/', fetchFn);

    const reply = await api.sendMessage({
      retailer: 'demo',
      conversationId: null,
      message: 'ring under 200',
    });

    const [url, init] = fetchFn.mock.calls[0];
    expect(url).toBe('http://api.test/api/v1/chat');
    expect(init?.method).toBe('POST');
    expect(JSON.parse(init?.body as string)).toEqual({
      retailer: 'demo',
      conversation_id: null,
      message: 'ring under 200',
    });
    expect(reply).toEqual({
      conversationId: 'abc',
      message: 'Here you go',
      products: [
        {
          id: 'ring-001',
          name: 'Band',
          priceCents: 4900,
          currency: 'USD',
          imageUrl: null,
          productUrl: '#product-ring-001',
        },
      ],
    });
  });

  it('loads retailer info', async () => {
    const fetchFn = vi.fn<typeof fetch>().mockResolvedValue(
      jsonResponse({
        id: 'demo',
        name: 'Demo',
        currency: 'USD',
        greeting: 'Hi',
        assistant_name: 'Gem',
        nudge: 'Looking for a gift?',
        suggestions: ['Gift under $100', 'Engagement rings'],
        colors: { primary: '#000', on_primary: '#fff', accent: '#abc' },
      }),
    );
    const info = await createApiClient('', fetchFn).getRetailer('demo');

    expect(fetchFn.mock.calls[0][0]).toBe('/api/v1/retailers/demo');
    expect(info).toEqual({
      id: 'demo',
      name: 'Demo',
      currency: 'USD',
      greeting: 'Hi',
      assistantName: 'Gem',
      nudge: 'Looking for a gift?',
      suggestions: ['Gift under $100', 'Engagement rings'],
      colors: { primary: '#000', onPrimary: '#fff', accent: '#abc' },
    });
  });

  it('fills in defaults when an older server leaves out the concierge settings', async () => {
    const fetchFn = vi.fn<typeof fetch>().mockResolvedValue(
      jsonResponse({
        id: 'demo',
        name: 'Demo',
        currency: 'USD',
        greeting: 'Hi',
        colors: { primary: '#000', on_primary: '#fff' },
      }),
    );
    const info = await createApiClient('', fetchFn).getRetailer('demo');

    expect(info.assistantName).toBe('');
    expect(info.nudge).toBe('');
    expect(info.suggestions).toEqual([]);
    expect(info.colors).toEqual({ primary: '#000', onPrimary: '#fff', accent: '#b58a3c' });
  });

  it('throws ApiError on a failed response', async () => {
    const fetchFn = vi.fn<typeof fetch>().mockResolvedValue(jsonResponse({}, 404));
    await expect(createApiClient('', fetchFn).getRetailer('nope')).rejects.toBeInstanceOf(ApiError);
  });
});
