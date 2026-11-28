// sw.js — гео по IP, профиль и раздача подмены по вкладкам.

import { lookupGeo, buildProfile } from './geo.js';
import { applySpoof } from './spoof.js';

const DEFAULT = {
  enabled: true,
  geo: null,
  profile: null,
  ts: 0,
  error: null,
  mode: 'js',
  // сайты, где расширение не трогает ничего: страница, фреймы и заголовки
  standdown: [],
};

// Домен самого челленджа Cloudflare. Только он: страницы, где он встречается,
// трогаем лишь по явному решению пользователя (кнопка в попапе).
const STANDBY_BUILTIN = ['challenges.cloudflare.com'];

async function getState() {
  const { st } = await chrome.storage.local.get('st');
  return { ...DEFAULT, ...(st || {}) };
}

async function patchState(p) {
  const s = { ...(await getState()), ...p };
  await chrome.storage.local.set({ st: s });
  return s;
}

function hostOf(url) {
  try {
    return new URL(url).hostname;
  } catch {
    return '';
  }
}

function standdownList(s) {
  return [...new Set([...(STANDBY_BUILTIN || []), ...((s && s.standdown) || [])])];
}

function isStanddown(host, list) {
  if (!host) return false;
  const h = host.toLowerCase();
  return list.some((x) => {
    const d = String(x).toLowerCase();
    return h === d || h.endsWith('.' + d);
  });
}

// navigator.languages у настоящего Chrome — «голые» теги, q-значения только в заголовке
function navLanguages(profile) {
  const base = String(profile.locale).split('-')[0];
  const out = [profile.locale];
  if (base !== profile.locale) out.push(base);
  if (!base.toLowerCase().startsWith('en')) out.push('en-US', 'en');
  for (const x of profile.languages || []) if (!out.includes(x)) out.push(x);
  return [...new Set(out)];
}

// ------------------------------------------------------------------ geo
async function ensureGeo(force) {
  const s = await getState();
  if (!force && s.profile && s.geo && Date.now() - (s.ts || 0) < 6 * 3600 * 1000) return s;
  try {
    const geo = await lookupGeo();
    const profile = buildProfile(geo, null);
    profile.languages = navLanguages(profile);
    return await patchState({ geo, profile, ts: Date.now(), error: null });
  } catch (e) {
    return await patchState({ error: 'гео: ' + (e && e.message ? e.message : e) });
  }
}

// ------------------------------------------------------------------ заголовок
async function applyHeader(profile) {
  try {
    const rules = [];
    if (profile && profile.acceptLanguage) {
      rules.push({
        id: 1,
        priority: 1,
        action: {
          type: 'modifyHeaders',
          requestHeaders: [
            { header: 'accept-language', operation: 'set', value: profile.acceptLanguage },
          ],
        },
        condition: {
          urlFilter: '*',
          resourceTypes: [
            'main_frame', 'sub_frame', 'stylesheet', 'script', 'image', 'font',
            'object', 'xmlhttprequest', 'ping', 'csp_report', 'media', 'websocket', 'other',
          ],
        },
      });
    }
    // на доменах из списка отступаем целиком: заголовок тоже не трогаем,
    // иначе Cloudflare увидит немецкий Accept-Language при русском JS
    const skip = standdownList(await getState());
    if (skip.length) {
      rules.push({
        id: 2,
        priority: 3,
        action: { type: 'allow' },
        condition: {
          requestDomains: skip,
          resourceTypes: [
            'main_frame', 'sub_frame', 'stylesheet', 'script', 'image', 'font',
            'object', 'xmlhttprequest', 'ping', 'csp_report', 'media', 'websocket', 'other',
          ],
        },
      });
    }
    await chrome.declarativeNetRequest.updateDynamicRules({
      removeRuleIds: [1, 2],
      addRules: rules,
    });
  } catch (e) {
    console.warn('[ip-locale] header', e);
  }
}

// ------------------------------------------------------------------ подмена
async function injectFrame(tabId, frameId, profile) {
  try {
    await chrome.scripting.executeScript({
      target: { tabId, frameIds: [frameId] },
      world: 'MAIN',
      func: applySpoof,
      args: [profile],
      injectImmediately: true,
    });
    return true;
  } catch (e) {
    // служебные страницы и закрытые вкладки — норма
    return false;
  }
}

async function injectAll(profile) {
  const tabs = await chrome.tabs.query({});
  const skip = standdownList(await getState());
  let n = 0;
  for (const t of tabs) {
    if (!t.id || !/^https?:/i.test(t.url || '')) continue;
    if (isStanddown(hostOf(t.url || ''), skip)) continue;
    try {
      await chrome.scripting.executeScript({
        target: { tabId: t.id, allFrames: true },
        world: 'MAIN',
        func: applySpoof,
        args: [profile],
        injectImmediately: true,
      });
      n++;
    } catch (e) {
      /* ignore */
    }
  }
  return n;
}

// ------------------------------------------------------------------ сообщения
chrome.runtime.onMessage.addListener((msg, sender, respond) => {
  (async () => {
    const s = await getState();
    if (!msg) return respond({ ok: false });

    if (msg.type === 'inject') {
      if (!s.enabled || !s.profile) return respond({ ok: false });
      const tabId = sender.tab && sender.tab.id;
      if (tabId == null) return respond({ ok: false });
      const skip = standdownList(s);
      // и домен вкладки, и домен самой рамки: челлендж Cloudflare живёт в своём фрейме
      const topHost = hostOf((sender.tab && sender.tab.url) || '');
      const frameHost = hostOf(sender.url || '');
      if (isStanddown(topHost, skip) || isStanddown(frameHost, skip)) {
        return respond({ ok: false, standdown: true });
      }
      const ok = await injectFrame(tabId, sender.frameId ?? 0, s.profile);
      return respond({ ok });
    }

    if (msg.type === 'set-standdown') {
      const host = String(msg.host || '').toLowerCase();
      if (!host) return respond({ ok: false });
      const cur = (s.standdown || []).filter((x) => x !== host);
      const next = await patchState({ standdown: msg.on ? [...cur, host] : cur });
      await applyHeader(next.profile);
      return respond({ ok: true, standdown: isStanddown(host, standdownList(next)) });
    }

    if (msg.type === 'status') {
      const list = standdownList(s);
      const host = hostOf(msg.url || '');
      return respond({
        enabled: s.enabled,
        ip: (s.geo && s.geo.ip) || '',
        country: (s.geo && s.geo.country) || '',
        city: (s.geo && (s.geo.city || s.geo.region)) || '',
        provider: (s.geo && s.geo.provider) || '',
        asn: (s.geo && s.geo.asn) || '',
        timezone: s.profile ? s.profile.timezone : '',
        locale: s.profile ? s.profile.locale : '',
        languages: (s.profile && s.profile.languages) || [],
        acceptLanguage: (s.profile && s.profile.acceptLanguage) || '',
        host,
        standdown: isStanddown(host, list),
        builtin: isStanddown(host, STANDBY_BUILTIN),
        error: s.error,
        age: s.ts ? Math.round((Date.now() - s.ts) / 60000) : null,
      });
    }

    if (msg.type === 'toggle') {
      const on = !!msg.enabled;
      await patchState({ enabled: on });
      if (!on) {
        await applyHeader(null);
        return respond({ ok: true, enabled: false, injected: 0 });
      }
      const st = await ensureGeo(false);
      if (!st.profile) return respond({ ok: false, error: st.error });
      await applyHeader(st.profile);
      const n = await injectAll(st.profile);
      return respond({ ok: true, enabled: true, injected: n });
    }

    if (msg.type === 'refresh') {
      const st = await ensureGeo(true);
      if (st.enabled && st.profile) {
        await applyHeader(st.profile);
        await injectAll(st.profile);
      }
      return respond({ ok: !!st.profile, error: st.error });
    }

    return respond({ ok: false, error: 'unknown' });
  })().catch((e) => respond({ ok: false, error: String(e) }));
  return true;
});

// ------------------------------------------------------------------ старт
async function boot() {
  const s = await ensureGeo(false);
  if (s.enabled && s.profile) {
    await applyHeader(s.profile);
  }
}

chrome.runtime.onInstalled.addListener(() => {
  chrome.alarms.create('geo', { periodInMinutes: 15 });
  boot();
});
chrome.runtime.onStartup.addListener(() => {
  chrome.alarms.create('geo', { periodInMinutes: 15 });
  boot();
});
chrome.alarms.onAlarm.addListener((a) => {
  if (a.name === 'geo') ensureGeo(true);
});
boot();
