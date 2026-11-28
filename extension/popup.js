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
  if (s.host) {
    $('site').textContent = s.standdown ? 'исключён' : 'применяется';
    $('site').style.color = s.standdown ? '#ffb3b9' : '';
    $('siteBtn').textContent = s.standdown ? 'Применять здесь' : 'Не применять здесь';
    $('siteBtn').disabled = !!s.builtin;
    $('siteBtn').title = s.builtin
      ? 'Этот домен в списке исключений по умолчанию (Turnstile)'
      : '';
  } else {
    $('site').textContent = '—';
    $('siteBtn').disabled = true;
  }

  if (s.error) {
    $('err').textContent = s.error;
    $('err').classList.remove('hidden');
  } else {
    $('err').classList.add('hidden');
  }
}

async function refresh() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  const s = await send({ type: 'status', url: (tab && tab.url) || '' });
  render(s);
}

$('siteBtn').addEventListener('click', async () => {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab || !tab.url) return;
  let host = '';
  try {
    host = new URL(tab.url).hostname;
  } catch {
    return;
  }
  const cur = await send({ type: 'status', url: tab.url });
  await send({ type: 'set-standdown', host, on: !cur.standdown });
  refresh();
});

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
