// geo.js — определение локации по IP и построение профиля (таймзона + языки).
// Никакого DOM и chrome.* — чистый модуль, чтобы можно было гонять из тестов.

// ---------------------------------------------------------------------------
// Страна -> основной язык (полный тег с регионом) + второстепенные + резервная TZ.
// Нужно только как резерв: если гео-сервис отдал язык/TZ, берём их.
// ---------------------------------------------------------------------------
export const COUNTRIES = {
  US: { n: 'США', l: 'en-US', a: ['es-US'], tz: 'America/New_York' },
  GB: { n: 'Великобритания', l: 'en-GB', a: [], tz: 'Europe/London' },
  CA: { n: 'Канада', l: 'en-CA', a: ['fr-CA'], tz: 'America/Toronto' },
  AU: { n: 'Австралия', l: 'en-AU', a: [], tz: 'Australia/Sydney' },
  NZ: { n: 'Новая Зеландия', l: 'en-NZ', a: [], tz: 'Pacific/Auckland' },
  IE: { n: 'Ирландия', l: 'en-IE', a: [], tz: 'Europe/Dublin' },
  DE: { n: 'Германия', l: 'de-DE', a: [], tz: 'Europe/Berlin' },
  AT: { n: 'Австрия', l: 'de-AT', a: [], tz: 'Europe/Vienna' },
  CH: { n: 'Швейцария', l: 'de-CH', a: ['fr-CH', 'it-CH'], tz: 'Europe/Zurich' },
  FR: { n: 'Франция', l: 'fr-FR', a: [], tz: 'Europe/Paris' },
  BE: { n: 'Бельгия', l: 'nl-BE', a: ['fr-BE', 'de-BE'], tz: 'Europe/Brussels' },
  NL: { n: 'Нидерланды', l: 'nl-NL', a: [], tz: 'Europe/Amsterdam' },
  LU: { n: 'Люксембург', l: 'fr-LU', a: ['de-LU'], tz: 'Europe/Luxembourg' },
  ES: { n: 'Испания', l: 'es-ES', a: ['ca-ES'], tz: 'Europe/Madrid' },
  PT: { n: 'Португалия', l: 'pt-PT', a: [], tz: 'Europe/Lisbon' },
  IT: { n: 'Италия', l: 'it-IT', a: [], tz: 'Europe/Rome' },
  GR: { n: 'Греция', l: 'el-GR', a: [], tz: 'Europe/Athens' },
  CY: { n: 'Кипр', l: 'el-CY', a: ['tr-CY'], tz: 'Asia/Nicosia' },
  MT: { n: 'Мальта', l: 'mt-MT', a: ['en-MT'], tz: 'Europe/Malta' },
  SE: { n: 'Швеция', l: 'sv-SE', a: [], tz: 'Europe/Stockholm' },
  NO: { n: 'Норвегия', l: 'nb-NO', a: [], tz: 'Europe/Oslo' },
  DK: { n: 'Дания', l: 'da-DK', a: [], tz: 'Europe/Copenhagen' },
  FI: { n: 'Финляндия', l: 'fi-FI', a: ['sv-FI'], tz: 'Europe/Helsinki' },
  IS: { n: 'Исландия', l: 'is-IS', a: [], tz: 'Atlantic/Reykjavik' },
  EE: { n: 'Эстония', l: 'et-EE', a: [], tz: 'Europe/Tallinn' },
  LV: { n: 'Латвия', l: 'lv-LV', a: [], tz: 'Europe/Riga' },
  LT: { n: 'Литва', l: 'lt-LT', a: [], tz: 'Europe/Vilnius' },
  PL: { n: 'Польша', l: 'pl-PL', a: [], tz: 'Europe/Warsaw' },
  CZ: { n: 'Чехия', l: 'cs-CZ', a: [], tz: 'Europe/Prague' },
  SK: { n: 'Словакия', l: 'sk-SK', a: [], tz: 'Europe/Bratislava' },
  HU: { n: 'Венгрия', l: 'hu-HU', a: [], tz: 'Europe/Budapest' },
  RO: { n: 'Румыния', l: 'ro-RO', a: [], tz: 'Europe/Bucharest' },
  BG: { n: 'Болгария', l: 'bg-BG', a: [], tz: 'Europe/Sofia' },
  HR: { n: 'Хорватия', l: 'hr-HR', a: [], tz: 'Europe/Zagreb' },
  SI: { n: 'Словения', l: 'sl-SI', a: [], tz: 'Europe/Ljubljana' },
  RS: { n: 'Сербия', l: 'sr-RS', a: [], tz: 'Europe/Belgrade' },
  BA: { n: 'Босния', l: 'bs-BA', a: [], tz: 'Europe/Sarajevo' },
  MK: { n: 'Северная Македония', l: 'mk-MK', a: [], tz: 'Europe/Skopje' },
  AL: { n: 'Албания', l: 'sq-AL', a: [], tz: 'Europe/Tirane' },
  ME: { n: 'Черногория', l: 'sr-ME', a: [], tz: 'Europe/Podgorica' },
  MD: { n: 'Молдавия', l: 'ro-MD', a: ['ru-MD'], tz: 'Europe/Chisinau' },
  UA: { n: 'Украина', l: 'uk-UA', a: ['ru-UA'], tz: 'Europe/Kyiv' },
  BY: { n: 'Беларусь', l: 'be-BY', a: ['ru-BY'], tz: 'Europe/Minsk' },
  RU: { n: 'Россия', l: 'ru-RU', a: [], tz: 'Europe/Moscow' },
  KZ: { n: 'Казахстан', l: 'kk-KZ', a: ['ru-KZ'], tz: 'Asia/Almaty' },
  UZ: { n: 'Узбекистан', l: 'uz-UZ', a: ['ru-UZ'], tz: 'Asia/Tashkent' },
  KG: { n: 'Киргизия', l: 'ky-KG', a: ['ru-KG'], tz: 'Asia/Bishkek' },
  TJ: { n: 'Таджикистан', l: 'tg-TJ', a: ['ru-TJ'], tz: 'Asia/Dushanbe' },
  TM: { n: 'Туркменистан', l: 'tk-TM', a: ['ru-TM'], tz: 'Asia/Ashgabat' },
  GE: { n: 'Грузия', l: 'ka-GE', a: [], tz: 'Asia/Tbilisi' },
  AM: { n: 'Армения', l: 'hy-AM', a: [], tz: 'Asia/Yerevan' },
  AZ: { n: 'Азербайджан', l: 'az-AZ', a: [], tz: 'Asia/Baku' },
  TR: { n: 'Турция', l: 'tr-TR', a: [], tz: 'Europe/Istanbul' },
  IL: { n: 'Израиль', l: 'he-IL', a: ['en-IL'], tz: 'Asia/Jerusalem' },
  SA: { n: 'Саудовская Аравия', l: 'ar-SA', a: [], tz: 'Asia/Riyadh' },
  AE: { n: 'ОАЭ', l: 'ar-AE', a: ['en-AE'], tz: 'Asia/Dubai' },
  QA: { n: 'Катар', l: 'ar-QA', a: [], tz: 'Asia/Qatar' },
  KW: { n: 'Кувейт', l: 'ar-KW', a: [], tz: 'Asia/Kuwait' },
  BH: { n: 'Бахрейн', l: 'ar-BH', a: [], tz: 'Asia/Bahrain' },
  OM: { n: 'Оман', l: 'ar-OM', a: [], tz: 'Asia/Muscat' },
  JO: { n: 'Иордания', l: 'ar-JO', a: [], tz: 'Asia/Amman' },
  LB: { n: 'Ливан', l: 'ar-LB', a: ['fr-LB'], tz: 'Asia/Beirut' },
  IQ: { n: 'Ирак', l: 'ar-IQ', a: ['ku-IQ'], tz: 'Asia/Baghdad' },
  IR: { n: 'Иран', l: 'fa-IR', a: [], tz: 'Asia/Tehran' },
  AF: { n: 'Афганистан', l: 'fa-AF', a: ['ps-AF'], tz: 'Asia/Kabul' },
  PK: { n: 'Пакистан', l: 'ur-PK', a: ['en-PK'], tz: 'Asia/Karachi' },
  IN: { n: 'Индия', l: 'en-IN', a: ['hi-IN'], tz: 'Asia/Kolkata' },
  BD: { n: 'Бангладеш', l: 'bn-BD', a: [], tz: 'Asia/Dhaka' },
  LK: { n: 'Шри-Ланка', l: 'si-LK', a: ['ta-LK'], tz: 'Asia/Colombo' },
  NP: { n: 'Непал', l: 'ne-NP', a: [], tz: 'Asia/Kathmandu' },
  TH: { n: 'Таиланд', l: 'th-TH', a: [], tz: 'Asia/Bangkok' },
  VN: { n: 'Вьетнам', l: 'vi-VN', a: [], tz: 'Asia/Ho_Chi_Minh' },
  KH: { n: 'Камбоджа', l: 'km-KH', a: [], tz: 'Asia/Phnom_Penh' },
  LA: { n: 'Лаос', l: 'lo-LA', a: [], tz: 'Asia/Vientiane' },
  MM: { n: 'Мьянма', l: 'my-MM', a: [], tz: 'Asia/Yangon' },
  MY: { n: 'Малайзия', l: 'ms-MY', a: ['en-MY'], tz: 'Asia/Kuala_Lumpur' },
  SG: { n: 'Сингапур', l: 'en-SG', a: ['zh-SG', 'ms-SG'], tz: 'Asia/Singapore' },
  ID: { n: 'Индонезия', l: 'id-ID', a: [], tz: 'Asia/Jakarta' },
  PH: { n: 'Филиппины', l: 'fil-PH', a: ['en-PH'], tz: 'Asia/Manila' },
  CN: { n: 'Китай', l: 'zh-CN', a: [], tz: 'Asia/Shanghai' },
  HK: { n: 'Гонконг', l: 'zh-HK', a: ['en-HK'], tz: 'Asia/Hong_Kong' },
  TW: { n: 'Тайвань', l: 'zh-TW', a: [], tz: 'Asia/Taipei' },
  MO: { n: 'Макао', l: 'zh-MO', a: ['pt-MO'], tz: 'Asia/Macau' },
  JP: { n: 'Япония', l: 'ja-JP', a: [], tz: 'Asia/Tokyo' },
  KR: { n: 'Южная Корея', l: 'ko-KR', a: [], tz: 'Asia/Seoul' },
  MN: { n: 'Монголия', l: 'mn-MN', a: [], tz: 'Asia/Ulaanbaatar' },
  MX: { n: 'Мексика', l: 'es-MX', a: [], tz: 'America/Mexico_City' },
  BR: { n: 'Бразилия', l: 'pt-BR', a: [], tz: 'America/Sao_Paulo' },
  AR: { n: 'Аргентина', l: 'es-AR', a: [], tz: 'America/Argentina/Buenos_Aires' },
  CL: { n: 'Чили', l: 'es-CL', a: [], tz: 'America/Santiago' },
  CO: { n: 'Колумбия', l: 'es-CO', a: [], tz: 'America/Bogota' },
  PE: { n: 'Перу', l: 'es-PE', a: [], tz: 'America/Lima' },
  VE: { n: 'Венесуэла', l: 'es-VE', a: [], tz: 'America/Caracas' },
  EC: { n: 'Эквадор', l: 'es-EC', a: [], tz: 'America/Guayaquil' },
  UY: { n: 'Уругвай', l: 'es-UY', a: [], tz: 'America/Montevideo' },
  PY: { n: 'Парагвай', l: 'es-PY', a: ['gn-PY'], tz: 'America/Asuncion' },
  BO: { n: 'Боливия', l: 'es-BO', a: [], tz: 'America/La_Paz' },
  CR: { n: 'Коста-Рика', l: 'es-CR', a: [], tz: 'America/Costa_Rica' },
  PA: { n: 'Панама', l: 'es-PA', a: [], tz: 'America/Panama' },
  GT: { n: 'Гватемала', l: 'es-GT', a: [], tz: 'America/Guatemala' },
  DO: { n: 'Доминикана', l: 'es-DO', a: [], tz: 'America/Santo_Domingo' },
  PR: { n: 'Пуэрто-Рико', l: 'es-PR', a: ['en-PR'], tz: 'America/Puerto_Rico' },
  CU: { n: 'Куба', l: 'es-CU', a: [], tz: 'America/Havana' },
  ZA: { n: 'ЮАР', l: 'en-ZA', a: ['af-ZA', 'zu-ZA'], tz: 'Africa/Johannesburg' },
  NG: { n: 'Нигерия', l: 'en-NG', a: ['ha-NG', 'ig-NG', 'yo-NG'], tz: 'Africa/Lagos' },
  KE: { n: 'Кения', l: 'sw-KE', a: ['en-KE'], tz: 'Africa/Nairobi' },
  EG: { n: 'Египет', l: 'ar-EG', a: [], tz: 'Africa/Cairo' },
  MA: { n: 'Марокко', l: 'ar-MA', a: ['fr-MA'], tz: 'Africa/Casablanca' },
  DZ: { n: 'Алжир', l: 'ar-DZ', a: ['fr-DZ'], tz: 'Africa/Algiers' },
  TN: { n: 'Тунис', l: 'ar-TN', a: ['fr-TN'], tz: 'Africa/Tunis' },
  LY: { n: 'Ливия', l: 'ar-LY', a: [], tz: 'Africa/Tripoli' },
  GH: { n: 'Гана', l: 'en-GH', a: [], tz: 'Africa/Accra' },
  ET: { n: 'Эфиопия', l: 'am-ET', a: [], tz: 'Africa/Addis_Ababa' },
  TZ: { n: 'Танзания', l: 'sw-TZ', a: ['en-TZ'], tz: 'Africa/Dar_es_Salaam' },
  UG: { n: 'Уганда', l: 'en-UG', a: ['sw-UG'], tz: 'Africa/Kampala' },
  SN: { n: 'Сенегал', l: 'fr-SN', a: ['wo-SN'], tz: 'Africa/Dakar' },
  CI: { n: 'Кот-д’Ивуар', l: 'fr-CI', a: [], tz: 'Africa/Abidjan' },
  CM: { n: 'Камерун', l: 'fr-CM', a: ['en-CM'], tz: 'Africa/Douala' },
  AO: { n: 'Ангола', l: 'pt-AO', a: [], tz: 'Africa/Luanda' },
  MZ: { n: 'Мозамбик', l: 'pt-MZ', a: [], tz: 'Africa/Maputo' },
  ZW: { n: 'Зимбабве', l: 'en-ZW', a: ['sn-ZW'], tz: 'Africa/Harare' },
};

const FLAGS = (cc) =>
  cc && /^[A-Z]{2}$/.test(cc)
    ? String.fromCodePoint(...[...cc].map((c) => 0x1f1e6 + c.charCodeAt(0) - 65))
    : '🌐';

export function flagOf(cc) {
  return FLAGS(cc);
}

export function isValidTimeZone(tz) {
  if (!tz || typeof tz !== 'string') return false;
  try {
    new Intl.DateTimeFormat('en-US', { timeZone: tz }).format();
    return true;
  } catch {
    return false;
  }
}

// ---------------------------------------------------------------------------
// Accept-Language. Собираем в том же порядке, в каком его строит сам Chrome:
// основной тег, его база с q=0.9, английский (если он не основной) 0.8/0.7,
// затем второстепенные языки.
// ---------------------------------------------------------------------------
export function buildAcceptLanguage(langs) {
  const seen = new Set();
  const parts = [];
  const add = (tag, q) => {
    if (!tag) return;
    const key = tag.toLowerCase();
    if (seen.has(key)) return;
    seen.add(key);
    parts.push(q == null ? tag : `${tag};q=${q.toFixed(1)}`);
  };

  const list = (langs || []).filter(Boolean);
  if (!list.length) return 'en-US,en;q=0.9';

  const primary = list[0];
  const base = primary.split('-')[0];
  add(primary);
  if (base !== primary) add(base, 0.9);

  const isEnglish = (t) => t.toLowerCase().startsWith('en');
  let q = 0.8;
  if (!isEnglish(primary)) {
    add('en-US', q);
    add('en', Math.max(0.5, q - 0.1));
    q = Math.max(0.5, q - 0.2);
  }
  for (const t of list.slice(1)) {
    if (isEnglish(t) && !isEnglish(primary)) continue;
    if (q < 0.4) break;
    add(t, q);
    q -= 0.1;
  }
  return parts.join(',');
}

// ---------------------------------------------------------------------------
// Гео по IP. Несколько сервисов подряд: если один недоступен/заблокирован —
// берём следующий. Все они отдают страну; TZ отдают почти все.
// ---------------------------------------------------------------------------
const PROVIDERS = [
  {
    name: 'ipwho.is',
    url: 'https://ipwho.is/?fields=ip,success,country,country_code,region,city,timezone,connection',
    parse(d) {
      if (!d || d.success === false || !d.ip) return null;
      return {
        ip: d.ip,
        country: d.country_code || '',
        countryName: d.country || '',
        region: d.region || '',
        city: d.city || '',
        timezone: d.timezone && d.timezone.id ? d.timezone.id : '',
        asn: d.connection && d.connection.asn ? `AS${d.connection.asn} ${d.connection.isp || ''}`.trim() : '',
      };
    },
  },
  {
    name: 'freeipapi.com',
    url: 'https://freeipapi.com/api/json',
    parse(d) {
      if (!d || !d.ipAddress) return null;
      return {
        ip: d.ipAddress,
        country: d.countryCode || '',
        countryName: d.countryName || '',
        region: d.regionName || '',
        city: d.cityName || '',
        timezone: (d.timeZones && d.timeZones[0]) || '',
        asn: '',
      };
    },
  },
  {
    name: 'ipapi.co',
    url: 'https://ipapi.co/json/',
    parse(d) {
      if (!d || !d.ip || d.error) return null;
      return {
        ip: d.ip,
        country: d.country_code || '',
        countryName: d.country_name || '',
        region: d.region || '',
        city: d.city || '',
        timezone: d.timezone || '',
        asn: d.asn || '',
      };
    },
  },
  {
    name: 'api.ip.sb',
    url: 'https://api.ip.sb/geoip',
    parse(d) {
      if (!d || !d.ip) return null;
      return {
        ip: d.ip,
        country: d.country_code || '',
        countryName: d.country || '',
        region: d.region || '',
        city: d.city || '',
        timezone: d.timezone || '',
        asn: d.asn ? `AS${d.asn} ${d.isp || ''}`.trim() : '',
      };
    },
  },
  {
    name: 'ipinfo.io',
    url: 'https://ipinfo.io/json',
    parse(d) {
      if (!d || !d.ip) return null;
      return {
        ip: d.ip,
        country: d.country || '',
        countryName: '',
        region: d.region || '',
        city: d.city || '',
        timezone: d.timezone || '',
        asn: (d.org || '').replace(/\s+/g, ' ').trim(),
      };
    },
  },
];

export async function lookupGeo({ timeout = 7000 } = {}) {
  const errors = [];
  for (const p of PROVIDERS) {
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), timeout);
    try {
      const res = await fetch(p.url, {
        signal: ctl.signal,
        cache: 'no-store',
        credentials: 'omit',
        headers: { accept: 'application/json' },
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      const g = p.parse(data);
      if (!g || !g.country) throw new Error('нет страны в ответе');
      g.provider = p.name;
      g.ts = Date.now();
      g.country = g.country.toUpperCase();
      if (!g.countryName) g.countryName = (COUNTRIES[g.country] || {}).n || g.country;
      return g;
    } catch (e) {
      errors.push(`${p.name}: ${e && e.message ? e.message : e}`);
    } finally {
      clearTimeout(timer);
    }
  }
  throw new Error(`ни один гео-сервис не ответил (${errors.join('; ')})`);
}

// Локали, которые Chrome реально умеет отдавать в Intl/navigator.
export function languagesFor(geo) {
  const c = COUNTRIES[geo.country] || null;
  if (c) return [c.l, ...(c.a || [])];
  return ['en-US'];
}

export function buildProfile(geo, manual) {
  if (manual && manual.timezone) {
    const tz = isValidTimeZone(manual.timezone) ? manual.timezone : 'UTC';
    const locale = manual.locale || 'en-US';
    const langs = [locale];
    if (!locale.toLowerCase().startsWith('en')) langs.push('en-US');
    return {
      timezone: tz,
      locale,
      languages: langs,
      acceptLanguage: buildAcceptLanguage(langs),
      source: 'manual',
    };
  }
  if (!geo) return null;
  const langs = languagesFor(geo);
  let tz = isValidTimeZone(geo.timezone) ? geo.timezone : '';
  if (!tz) {
    const c = COUNTRIES[geo.country];
    tz = c && isValidTimeZone(c.tz) ? c.tz : 'UTC';
  }
  return {
    timezone: tz,
    locale: langs[0],
    languages: langs,
    acceptLanguage: buildAcceptLanguage(langs),
    source: geo.provider || 'geo',
  };
}
