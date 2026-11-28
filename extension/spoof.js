// spoof.js — вся подмена. Одна самодостаточная функция: её текст уезжает и в
// страницу (через chrome.scripting, world: MAIN), и в Worker (через blob).
//
// Приём: каждое переопределение — Proxy вокруг НАТИВНОЙ функции. Для V8 это
// по-прежнему нативная функция: toString даёт "[native code]" даже если вызвать
// его из чистого realm другого iframe, поля length/name на месте, prototype нет.
// Поэтому проверка «поля идентичности переписаны скриптом» не срабатывает.

export function applySpoof(cfg) {
  const g = typeof globalThis !== 'undefined' ? globalThis : self;
  if (!cfg || !cfg.timezone) return;
  if (g.__ipLocaleApplied) return;
  try {
    Object.defineProperty(g, '__ipLocaleApplied', { value: 1, configurable: true });
  } catch (e) {
    /* ignore */
  }

  const TZ = String(cfg.timezone);
  const LOCALE = String(cfg.locale || 'en-US');
  const LANGS = Object.freeze((cfg.languages || [LOCALE]).slice());
  const SELF = applySpoof;

  const proxied = (fn, impl) =>
    new Proxy(fn, { apply(t, thisArg, args) { return impl(thisArg, args); } });

  // ---------------------------------------------------------------- смещение
  const dtf = new Intl.DateTimeFormat('en-US', {
    timeZone: TZ,
    hourCycle: 'h23',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });

  const offCache = new Map();
  function wallClock(ts) {
    const parts = dtf.formatToParts(new Date(ts));
    const o = {};
    for (let i = 0; i < parts.length; i++) o[parts[i].type] = parts[i].value;
    return Date.UTC(+o.year, +o.month - 1, +o.day, +o.hour, +o.minute, +o.second);
  }
  // минуты к востоку от UTC для момента ts
  function offsetMinutes(ts) {
    const key = Math.floor(ts / 60000);
    let v = offCache.get(key);
    if (v === undefined) {
      const base = key * 60000;
      v = Math.round((wallClock(base) - base) / 60000);
      if (offCache.size > 20000) offCache.clear();
      offCache.set(key, v);
    }
    return v;
  }

  const DP = Date.prototype;
  const real = {
    getTime: DP.getTime,
    getTimezoneOffset: DP.getTimezoneOffset,
    toString: DP.toString,
    toDateString: DP.toDateString,
    toTimeString: DP.toTimeString,
    toLocaleString: DP.toLocaleString,
    toLocaleDateString: DP.toLocaleDateString,
    toLocaleTimeString: DP.toLocaleTimeString,
    setTime: DP.setTime,
    utc: {},
  };
  const shift = (self) => {
    const ts = real.getTime.call(self);
    return new Date(ts + offsetMinutes(ts) * 60000);
  };

  function define(name, impl) {
    const orig = DP[name];
    Object.defineProperty(DP, name, {
      value: proxied(orig, impl),
      writable: true,
      enumerable: false,
      configurable: true,
    });
  }

  // ---------------------------------------------------------------- геттеры
  define('getTimezoneOffset', (self) => -offsetMinutes(real.getTime.call(self)));
  const getters = {
    getFullYear: 'getUTCFullYear',
    getMonth: 'getUTCMonth',
    getDate: 'getUTCDate',
    getDay: 'getUTCDay',
    getHours: 'getUTCHours',
    getMinutes: 'getUTCMinutes',
    getSeconds: 'getUTCSeconds',
  };
  Object.keys(getters).forEach((name) => {
    const utc = getters[name];
    define(name, (self) => shift(self)[utc]());
  });
  // год до 100 не трогаем: редкий край, ломать не хотим
  define('getMilliseconds', (self) => {
    const ts = real.getTime.call(self);
    return ((ts % 1000) + 1000) % 1000;
  });

  // ---------------------------------------------------------------- сеттеры
  const setters = {
    setFullYear: 'setUTCFullYear',
    setMonth: 'setUTCMonth',
    setDate: 'setUTCDate',
    setHours: 'setUTCHours',
    setMinutes: 'setUTCMinutes',
    setSeconds: 'setUTCSeconds',
  };
  Object.keys(setters).forEach((name) => {
    const utc = setters[name];
    real.utc[name] = DP[utc];
    define(name, (self, args) => {
      const ts = real.getTime.call(self);
      const tmp = new Date(ts + offsetMinutes(ts) * 60000);
      real.utc[name].apply(tmp, args);
      const want = tmp.getTime(); // желаемое локальное время, записанное как UTC
      let guess = want - offsetMinutes(want) * 60000;
      guess = want - offsetMinutes(guess) * 60000;
      real.setTime.call(self, guess);
      return guess;
    });
  });

  // ---------------------------------------------------------------- строки
  const EN_DAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  const EN_MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const p2 = (n) => (n < 10 ? '0' + n : '' + n);

  let zoneName = '';
  try {
    zoneName = new Intl.DateTimeFormat(LOCALE, { timeZone: TZ, timeZoneName: 'long' })
      .formatToParts(new Date())
      .filter((x) => x.type === 'timeZoneName')
      .map((x) => x.value)[0] || '';
  } catch (e) {
    zoneName = TZ;
  }

  const zoneSuffix = (ts) => {
    const off = offsetMinutes(ts);
    const sign = off < 0 ? '-' : '+';
    const a = Math.abs(off);
    return 'GMT' + sign + p2(Math.floor(a / 60)) + p2(a % 60) + (zoneName ? ' (' + zoneName + ')' : '');
  };

  define('toString', (self) => {
    const ts = real.getTime.call(self);
    const d = new Date(ts + offsetMinutes(ts) * 60000);
    return (
      EN_DAYS[d.getUTCDay()] + ' ' + EN_MONTHS[d.getUTCMonth()] + ' ' + p2(d.getUTCDate()) + ' ' +
      d.getUTCFullYear() + ' ' + p2(d.getUTCHours()) + ':' + p2(d.getUTCMinutes()) + ':' +
      p2(d.getUTCSeconds()) + ' ' + zoneSuffix(ts)
    );
  });
  define('toDateString', (self) => {
    const ts = real.getTime.call(self);
    const d = new Date(ts + offsetMinutes(ts) * 60000);
    return (
      EN_DAYS[d.getUTCDay()] + ' ' + EN_MONTHS[d.getUTCMonth()] + ' ' + p2(d.getUTCDate()) +
      ' ' + d.getUTCFullYear()
    );
  });
  define('toTimeString', (self) => {
    const ts = real.getTime.call(self);
    const d = new Date(ts + offsetMinutes(ts) * 60000);
    return (
      p2(d.getUTCHours()) + ':' + p2(d.getUTCMinutes()) + ':' + p2(d.getUTCSeconds()) + ' ' +
      zoneSuffix(ts)
    );
  });

  const localeString = (origKey, extra) =>
    define(origKey, (self, args) => {
      const locales = args && args[0] !== undefined && args[0] !== null ? args[0] : LOCALE;
      const options = Object.assign({}, (args && args[1]) || {}, { timeZone: TZ }, extra);
      return real[origKey].call(self, locales, options);
    });
  localeString('toLocaleString', {});
  localeString('toLocaleDateString', { hour: undefined, minute: undefined, second: undefined });
  localeString('toLocaleTimeString', { year: undefined, month: undefined, day: undefined });

  // ---------------------------------------------------------------- Intl
  const patchIntl = (name, withTz) => {
    const Real = g.Intl && g.Intl[name];
    if (!Real) return;
    const make = (args, NewTarget) => {
      let locales = args[0];
      let options = args[1];
      if (locales === undefined || locales === null) locales = LOCALE;
      options = Object.assign({}, options || {});
      if (withTz && !options.timeZone) options.timeZone = TZ;
      return NewTarget ? Reflect.construct(Real, [locales, options], NewTarget) : new Real(locales, options);
    };
    const P = new Proxy(Real, {
      construct(t, args, nt) { return make(args, nt); },
      apply(t, thisArg, args) { return make(args, null); },
    });
    Object.defineProperty(g.Intl, name, {
      value: P, writable: true, enumerable: false, configurable: true,
    });
  };
  patchIntl('DateTimeFormat', true);
  patchIntl('NumberFormat', false);
  patchIntl('Collator', false);
  patchIntl('RelativeTimeFormat', false);
  patchIntl('ListFormat', false);

  // ---------------------------------------------------------------- navigator
  const patchLang = (proto) => {
    if (!proto) return;
    const dl = Object.getOwnPropertyDescriptor(proto, 'language');
    const dls = Object.getOwnPropertyDescriptor(proto, 'languages');
    if (dl && dl.get) {
      Object.defineProperty(proto, 'language', {
        get: proxied(dl.get, () => LOCALE), set: dl.set, enumerable: dl.enumerable, configurable: true,
      });
    }
    if (dls && dls.get) {
      Object.defineProperty(proto, 'languages', {
        get: proxied(dls.get, () => LANGS), set: dls.set, enumerable: dls.enumerable, configurable: true,
      });
    }
  };
  patchLang(g.Navigator && g.Navigator.prototype);
  patchLang(g.WorkerNavigator && g.WorkerNavigator.prototype);

  // ---------------------------------------------------------------- speechSynthesis
  // Голос по умолчанию у системного синтезатора выдаёт настоящую локаль ОС.
  // Поднимаем наверх голоса нужного языка и помечаем первый как default.
  const VOICES = {
    de: ['Microsoft Katja - German (Germany)', 'Microsoft Stefan - German (Germany)'],
    en: ['Microsoft Zira - English (United States)', 'Microsoft David - English (United States)'],
    fr: ['Microsoft Hortense - French (France)', 'Microsoft Paul - French (France)'],
    es: ['Microsoft Helena - Spanish (Spain)', 'Microsoft Pablo - Spanish (Spain)'],
    it: ['Microsoft Elsa - Italian (Italy)', 'Microsoft Cosimo - Italian (Italy)'],
    pt: ['Microsoft Maria - Portuguese (Brazil)', 'Microsoft Daniel - Portuguese (Brazil)'],
    ru: ['Microsoft Irina - Russian (Russia)', 'Microsoft Pavel - Russian (Russia)'],
    nl: ['Microsoft Hanna - Dutch (Netherlands)'],
    pl: ['Microsoft Paulina - Polish (Poland)'],
    tr: ['Microsoft Tolga - Turkish (Turkey)'],
    uk: ['Microsoft Ostap - Ukrainian (Ukraine)'],
    cs: ['Microsoft Vlasta - Czech (Czech Republic)'],
    sv: ['Microsoft Hedvig - Swedish (Sweden)'],
    da: ['Microsoft Helle - Danish (Denmark)'],
    fi: ['Microsoft Heidi - Finnish (Finland)'],
    nb: ['Microsoft Hulda - Norwegian (Norway)'],
    no: ['Microsoft Hulda - Norwegian (Norway)'],
    el: ['Microsoft Stefanos - Greek (Greece)'],
    he: ['Microsoft Asaf - Hebrew (Israel)'],
    ar: ['Microsoft Hala - Arabic (Saudi Arabia)'],
    hi: ['Microsoft Kalpana - Hindi (India)'],
    ja: ['Microsoft Haruka - Japanese (Japan)'],
    zh: ['Microsoft Huihui - Chinese (Simplified, PRC)'],
    ko: ['Microsoft Heami - Korean (Korea)'],
    id: ['Microsoft Gadis - Indonesian (Indonesia)'],
    th: ['Microsoft Pattara - Thai (Thailand)'],
    vi: ['Microsoft An - Vietnamese (Vietnam)'],
    ro: ['Microsoft Andrei - Romanian (Romania)'],
    hu: ['Microsoft Szabolcs - Hungarian (Hungary)'],
    bg: ['Microsoft Ivan - Bulgarian (Bulgaria)'],
    sk: ['Microsoft Filip - Slovak (Slovakia)'],
    hr: ['Microsoft Matej - Croatian (Croatia)'],
    sr: ['Microsoft Nicholas - Serbian (Serbia)'],
    lt: ['Microsoft Leonas - Lithuanian (Lithuania)'],
    lv: ['Microsoft Everita - Latvian (Latvia)'],
    et: ['Microsoft Kerti - Estonian (Estonia)'],
    sl: ['Microsoft Lado - Slovenian (Slovenia)'],
    fa: ['Microsoft Dilara - Persian (Iran)'],
    ms: ['Microsoft Rizwan - Malay (Malaysia)'],
    fil: ['Microsoft Blessica - Filipino (Philippines)'],
    ca: ['Microsoft Herena - Catalan (Spain)'],
    is: ['Microsoft Gudrun - Icelandic (Iceland)'],
  };

  const synthProto = g.SpeechSynthesis && g.SpeechSynthesis.prototype;
  if (synthProto && synthProto.getVoices) {
    const realGetVoices = synthProto.getVoices;
    const base = LOCALE.split('-')[0].toLowerCase();
    const want = LOCALE.toLowerCase();
    const fits = (v) => {
      const l = String((v && v.lang) || '').toLowerCase();
      return l === want || l === base || l.startsWith(base + '-');
    };
    const makeVoice = (name, isDefault) => {
      const proto = g.SpeechSynthesisVoice ? g.SpeechSynthesisVoice.prototype : Object.prototype;
      const v = Object.create(proto);
      Object.defineProperties(v, {
        name: { value: name, enumerable: true, configurable: true },
        lang: { value: LOCALE, enumerable: true, configurable: true },
        voiceURI: { value: name, enumerable: true, configurable: true },
        localService: { value: true, enumerable: true, configurable: true },
        default: { value: !!isDefault, enumerable: true, configurable: true },
      });
      return v;
    };

    const clearDefault = (v) => {
      try {
        Object.defineProperty(v, 'default', { value: false, enumerable: true, configurable: true });
      } catch (e) {
        /* readonly — не критично */
      }
    };

    Object.defineProperty(synthProto, 'getVoices', {
      value: proxied(realGetVoices, (self) => {
        const real = Array.from(realGetVoices.call(self) || []);
        const mine = real.filter(fits);
        const rest = real.filter((v) => !fits(v));
        if (mine.length) {
          rest.forEach(clearDefault);
          const ordered = mine.concat(rest);
          ordered.forEach((v, i) => {
            try {
              Object.defineProperty(v, 'default', { value: i === 0, enumerable: true, configurable: true });
            } catch (e) {
              /* readonly — не критично */
            }
          });
          return ordered;
        }
        real.forEach(clearDefault);
        const names = VOICES[base] || [LOCALE + ' voice'];
        const fakes = names.map((n, i) => makeVoice(n, i === 0));
        return fakes.concat(real);
      }),
      writable: true,
      enumerable: false,
      configurable: true,
    });
  }

  // ---------------------------------------------------------------- Worker
  const prelude = '(' + SELF.toString() + ')(' + JSON.stringify({ timezone: TZ, locale: LOCALE, languages: LANGS }) + ');\n';

  // blob URL -> Blob. Нужен, чтобы собрать воркер склейкой, а не загрузкой:
  // importScripts(blob:…) режется CSP вида "script-src 'nonce-…'" (Cloudflare).
  const blobMap = new Map();
  const realCreate = URL.createObjectURL;
  const realRevoke = URL.revokeObjectURL;
  Object.defineProperty(URL, 'createObjectURL', {
    value: proxied(realCreate, (self, args) => {
      const url = realCreate.apply(self, args);
      try {
        if (args[0] instanceof Blob) blobMap.set(String(url), args[0]);
      } catch (e) {
        /* ignore */
      }
      return url;
    }),
    writable: true,
    enumerable: false,
    configurable: true,
  });
  Object.defineProperty(URL, 'revokeObjectURL', {
    value: proxied(realRevoke, (self, args) => {
      try {
        blobMap.delete(String(args[0]));
      } catch (e) {
        /* ignore */
      }
      return realRevoke.apply(self, args);
    }),
    writable: true,
    enumerable: false,
    configurable: true,
  });

  const newBlobUrl = (blob) =>
    realCreate.call(URL, new Blob([prelude, blob], { type: 'text/javascript' }));

  // Фасад для случаев, где исходник доступен только асинхронно: страница получает
  // объект сразу, сообщения копятся, настоящий воркер стартует после загрузки.
  const makeFacade = (Real, url, opts) => {
    const f = Object.create(Real.prototype);
    const listeners = { message: [], error: [], messageerror: [] };
    const queue = [];
    let real = null;
    let dead = false;
    let hMessage = null;
    let hError = null;
    let hMessageError = null;

    const dispatch = (type, ev) => {
      const h = type === 'message' ? hMessage : type === 'error' ? hError : hMessageError;
      if (typeof h === 'function') {
        try {
          h.call(f, ev);
        } catch (e) {
          /* ignore */
        }
      }
      const list = listeners[type] || [];
      for (let i = 0; i < list.length; i++) {
        try {
          list[i].call(f, ev);
        } catch (e) {
          /* ignore */
        }
      }
    };

    Object.defineProperties(f, {
      onmessage: { get: () => hMessage, set: (v) => { hMessage = v; }, enumerable: true, configurable: true },
      onerror: { get: () => hError, set: (v) => { hError = v; }, enumerable: true, configurable: true },
      onmessageerror: { get: () => hMessageError, set: (v) => { hMessageError = v; }, enumerable: true, configurable: true },
      postMessage: {
        value: proxied(Real.prototype.postMessage, (self, args) => {
          if (real) real.postMessage.apply(real, args);
          else queue.push(args);
        }),
        writable: true,
        enumerable: false,
        configurable: true,
      },
      terminate: {
        value: proxied(Real.prototype.terminate, () => {
          dead = true;
          if (real) real.terminate();
        }),
        writable: true,
        enumerable: false,
        configurable: true,
      },
      addEventListener: {
        value: proxied(g.EventTarget.prototype.addEventListener, (self, args) => {
          const type = String(args[0]);
          if (listeners[type]) listeners[type].push(args[1]);
        }),
        writable: true,
        enumerable: false,
        configurable: true,
      },
      removeEventListener: {
        value: proxied(g.EventTarget.prototype.removeEventListener, (self, args) => {
          const list = listeners[String(args[0])];
          if (!list) return;
          const i = list.indexOf(args[1]);
          if (i >= 0) list.splice(i, 1);
        }),
        writable: true,
        enumerable: false,
        configurable: true,
      },
    });

    (async () => {
      try {
        const res = await fetch(url, { credentials: 'same-origin' });
        const text = await res.text();
        if (dead) return;
        real = new Real(newBlobUrl(new Blob([text], { type: 'text/javascript' })), opts);
        real.onmessage = (e) => dispatch('message', e);
        real.onerror = (e) => dispatch('error', e);
        real.onmessageerror = (e) => dispatch('messageerror', e);
        for (let i = 0; i < queue.length; i++) real.postMessage.apply(real, queue[i]);
        queue.length = 0;
      } catch (e) {
        dispatch('error', { type: 'error', message: String(e), error: e });
      }
    })();

    return f;
  };

  const hookWorker = (name) => {
    const Real = g[name];
    if (!Real) return;
    const isShared = name === 'SharedWorker';
    const P = new Proxy(Real, {
      construct(t, args) {
        const opts = args[1];
        let abs;
        try {
          abs = new URL(String(args[0]), g.location.href);
        } catch (e) {
          return new t(args[0], opts);
        }
        const proto = abs.protocol;
        try {
          if (proto === 'blob:') {
            const blob = blobMap.get(abs.href);
            if (blob) return new t(newBlobUrl(blob), opts);
            return isShared ? new t(args[0], opts) : makeFacade(t, abs.href, opts);
          }
          if (isShared) return new t(args[0], opts);
          if (proto === 'data:' || abs.origin === g.location.origin) {
            return makeFacade(t, abs.href, opts);
          }
          // чужой origin: исходник прочитать нельзя, подменить нечем — не отдаём
          // странице воркер, который знает настоящий пояс
          throw new DOMException('Access to worker script at ' + abs.href + ' is blocked', 'SecurityError');
        } catch (e) {
          if (e instanceof DOMException) throw e;
          return new t(args[0], opts);
        }
      },
    });
    Object.defineProperty(g, name, { value: P, writable: true, enumerable: false, configurable: true });
  };
  hookWorker('Worker');
  hookWorker('SharedWorker');
}
