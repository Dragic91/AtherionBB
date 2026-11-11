// Toasts (WEBSITE §3.6): max 3, auto-dismiss 6 s (errors stay until closed), pause on hover/focus.
import { t } from '../i18n/index.ts';

export type ToastKind = 'info' | 'success' | 'warn' | 'error';

export function toast(kind: ToastKind, message: string) {
  const host = document.getElementById('toasts');
  if (!host) return;
  while (host.children.length >= 3) host.firstElementChild?.remove();
  const el = document.createElement('div');
  el.className = `toast toast--${kind}`;
  el.setAttribute('role', kind === 'error' ? 'alert' : 'status');
  const p = document.createElement('p');
  p.textContent = message;
  const close = document.createElement('button');
  close.type = 'button';
  close.setAttribute('aria-label', t('toast.close'));
  close.textContent = '×';
  close.addEventListener('click', () => el.remove());
  el.append(p, close);
  host.append(el);
  if (kind === 'error') return;
  let timer = window.setTimeout(() => el.remove(), 6000);
  const pause = () => window.clearTimeout(timer);
  const resume = () => { timer = window.setTimeout(() => el.remove(), 3000); };
  el.addEventListener('mouseenter', pause);
  el.addEventListener('focusin', pause);
  el.addEventListener('mouseleave', resume);
  el.addEventListener('focusout', resume);
}
