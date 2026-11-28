// popup.js
const $ = (id) => document.getElementById(id);
let POLL = null;
let BUSY = false;

const send = (msg) => chrome.runtime.sendMessage(msg);

function ago(min) {
  if (min == null) return '';
  if (min < 1) return 'только что';
  if (min < 60) return `${min} мин назад`;
  return `${Math.round(min / 60)} ч назад`;
}

function render(s) {
  if (!s) {
    $('err').textContent = 'нет ответа от расширения';
    $('err').classList.remove('hidden');
    return;
  }
  $('on').checked = !!s.enabled;
  $('sub').textContent = s.enabled ? 'следует за IP' : 'выключено';
  $('flag').textContent = s.country || '—';
  $('place').textContent = [s.city].filter(Boolean).join(', ') || '—';
  $('ip').textContent = s.ip ? s.ip + (s.asn ? '  ·  ' + s.asn : '') : '—';
  $('src').textContent = s.provider || '—';
  $('age').textContent = ago(s.age);
  $('tz').textContent = s.timezone || '—';
  $('loc').textContent = s.locale || '—';
  $('langs').textContent = (s.languages || []).join(', ') || '—';
  $('al').textContent = s.acceptLanguage || '—';
  $('mode').textContent = s.enabled ? 'расширение (JS)' : 'выключено';

  if (s.error) {
    $('err').textContent = s.error;
    $('err').classList.remove('hidden');
  } else {
    $('err').classList.add('hidden');
  }
}

async function refresh() {
  const s = await send({ type: 'status' });
  render(s);
}

$('on').addEventListener('change', async (e) => {
  if (BUSY) return;
  BUSY = true;
  $('on').disabled = true;
  const on = e.target.checked;
  await send({ type: 'toggle', enabled: on });
  if (!on) {
    $('note').classList.remove('hidden');
  } else {
    $('note').classList.add('hidden');
  }
  $('on').disabled = false;
  BUSY = false;
  refresh();
});

$('refresh').addEventListener('click', async (e) => {
  e.target.disabled = true;
  e.target.textContent = 'ищу…';
  await send({ type: 'refresh' });
  refresh();
  e.target.disabled = false;
  e.target.textContent = 'Перепроверить IP';
});

$('reload').addEventListener('click', async () => {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (tab) chrome.tabs.reload(tab.id);
  window.close();
});

refresh();
POLL = setInterval(refresh, 2000);
window.addEventListener('unload', () => clearInterval(POLL));
