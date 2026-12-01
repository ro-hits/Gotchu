import { h, render } from 'preact';
import { createApiClient } from './api/client';
import { getHost } from './host';
import { App } from './ui/App';
import styles from './ui/styles.css?inline';

const ROOT_ID = 'gotchu-root';

/** Finds the <script data-retailer="..."> tag that loaded us. */
export function findScript(doc: Document = document): HTMLScriptElement | null {
  const current = doc.currentScript;
  if (current instanceof HTMLScriptElement && current.dataset.retailer) {
    return current;
  }
  // currentScript is null for module scripts, which is how the dev server loads us.
  return doc.querySelector<HTMLScriptElement>('script[data-retailer]');
}

/** Where the API lives: data-api-base if given, otherwise wherever the script came from. */
export function apiBaseFor(script: HTMLScriptElement): string {
  if (script.dataset.apiBase !== undefined) {
    return script.dataset.apiBase;
  }
  return new URL(script.src, window.location.href).origin;
}

export function mount(script: HTMLScriptElement, doc: Document = document): HTMLElement | null {
  const retailer = script.dataset.retailer;
  if (!retailer) {
    console.warn('[gotchu] The script tag needs a data-retailer attribute.');
    return null;
  }
  if (doc.getElementById(ROOT_ID)) {
    return null;
  }

  const container = doc.createElement('div');
  container.id = ROOT_ID;
  const shadow = container.attachShadow({ mode: 'open' });
  const style = doc.createElement('style');
  style.textContent = styles;
  const target = doc.createElement('div');
  shadow.append(style, target);
  doc.body.appendChild(container);

  render(
    h(App, {
      retailer,
      api: createApiClient(apiBaseFor(script)),
      host: getHost(retailer),
    }),
    target,
  );
  return container;
}

// Read currentScript now: it is only set while this file first runs.
const script = findScript();
if (script) {
  const start = () => mount(script);
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', start, { once: true });
  } else {
    start();
  }
}
