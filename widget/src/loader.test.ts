import { afterEach, describe, expect, it, vi } from 'vitest';
import { apiBaseFor, findScript, mount } from './loader';

function addScript(attrs: Record<string, string>): HTMLScriptElement {
  const script = document.createElement('script');
  for (const [key, value] of Object.entries(attrs)) {
    script.setAttribute(key, value);
  }
  document.body.appendChild(script);
  return script;
}

afterEach(() => {
  document.body.innerHTML = '';
  vi.unstubAllGlobals();
});

describe('loader', () => {
  it('finds the script tag and works out the API base', () => {
    addScript({ src: 'https://cdn.example.com/gotchu.js', 'data-retailer': 'demo' });
    const script = findScript();

    expect(script?.dataset.retailer).toBe('demo');
    expect(apiBaseFor(script!)).toBe('https://cdn.example.com');
  });

  it('uses data-api-base when given', () => {
    const script = addScript({
      src: 'https://cdn.example.com/gotchu.js',
      'data-retailer': 'demo',
      'data-api-base': 'https://api.example.com',
    });
    expect(apiBaseFor(script)).toBe('https://api.example.com');
  });

  it('mounts once, inside a shadow root', () => {
    vi.stubGlobal('fetch', vi.fn().mockReturnValue(new Promise(() => {})));
    const script = addScript({ src: '/gotchu.js', 'data-retailer': 'demo' });

    const container = mount(script);
    expect(container?.shadowRoot?.querySelector('style')).not.toBeNull();
    const launcher = container?.shadowRoot?.querySelector('.launcher');
    expect(launcher?.getAttribute('aria-label')).toBe('Open shopping assistant');
    expect(mount(script)).toBeNull();
  });

  it('does nothing without data-retailer', () => {
    vi.spyOn(console, 'warn').mockImplementation(() => {});
    const script = addScript({ src: '/gotchu.js' });
    expect(mount(script)).toBeNull();
  });
});
