// общие функции для всех страниц
const nbsp = /\u00a0/g;
const fmtMoney = n => (n === null || n === undefined) ? '—' : new Intl.NumberFormat('ru-RU').format(Math.round(n)).replace(nbsp, ' ') + ' ₸';
const fmtPct = (x, d = 0) => (x === null || x === undefined) ? '—' : (x * 100).toFixed(d) + '%';
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const fmtDate = iso => iso ? new Date(iso + (iso.endsWith('Z') || iso.includes('+') ? '' : 'Z')).toLocaleString('ru-RU', {day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit'}) : '';

async function api(path, opts = {}) {
  const init = {credentials: 'same-origin', ...opts};
  if (opts.body && !(opts.body instanceof FormData)) { init.headers = {'Content-Type': 'application/json'}; init.body = JSON.stringify(opts.body); }
  const res = await fetch(path, init);
  if (res.status === 401) { location = '/'; return; }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    let msg = data.detail;
    if (Array.isArray(msg)) msg = msg.map(e => `${(e.loc || []).slice(-1)[0]}: ${e.msg}`).join('; ');
    throw new Error(msg || `Ошибка ${res.status}`);
  }
  return data;
}

const STATUS_TONE = {OFFER_READY: 'ok', DISBURSED: 'ok', ACCEPTED: 'ok', DECLINED: 'bad', INFO_REQUIRED: 'warn', MANUAL_REVIEW: 'warn', WITHDRAWN: 'bad'};
const badge = (status, label) => `<span class="badge ${STATUS_TONE[status] || ''}">${esc(label)}</span>`;

function tracker(progress) {
  return '<div class="tracker">' + progress.map((s, i) =>
    `<div class="step ${s.state}"><div class="dot">${s.state === 'done' ? '✓' : i + 1}</div>${esc(s.title)}</div>`).join('') + '</div>';
}
function timeline(items) {
  if (!items.length) return '<p class="muted">Событий пока нет.</p>';
  return '<ul class="timeline">' + [...items].reverse().map(e =>
    `<li>${esc(e.message)}<small>${fmtDate(e.ts)} · ${esc(e.actor)}</small></li>`).join('') + '</ul>';
}
function alertBox(tone, html) { return `<div class="alert ${tone}">${html}</div>`; }
function toast(el, tone, text) { el.innerHTML = alertBox(tone, esc(text)); }
