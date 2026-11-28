#!/usr/bin/env python3
"""
IP Locale - таймзона и языки по IP, на уровне движка Chrome (режим движка).

Почему не расширение: с Chrome 121+ команды Emulation.setTimezoneOverride /
setLocaleOverride отдаются только «доверенному» клиенту. Расширение через
chrome.debugger получает -32000 "Timezone override is only available to
trusted clients"; язык при этом подменить можно — отсюда расхождение
страница/Worker и палево на cleanip. Клиент, подключённый по
--remote-debugging-port, доверенный: TZ и локаль ставятся внутри движка,
Date.prototype остаётся нативным.

Что делает скрипт:
  1. узнаёт страну/город/TZ по IP;
  2. запускает Chrome с портом отладки и отдельным профилем;
  3. на каждую вкладку ставит TZ + локаль + Accept-Language через CDP;
  4. авто-подключение к воркерам/iframe с паузой до применения — чтобы
     Worker не увидел настоящее значение;
  5. следит за новыми вкладками и раз в N минут перепроверяет IP.

Зависимостей нет — только стандартная библиотека.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import secrets
import socket
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

APP = "TZ & Lang by IP"
HERE = os.path.dirname(os.path.abspath(__file__))
STATE_DIR = os.path.join(os.environ.get("LOCALAPPDATA", HERE), "IPLocale")
LOG_PATH = os.path.join(STATE_DIR, "iplocale.log")

# ---------------------------------------------------------------------------
# страна -> язык (полный тег) + второстепенные; резервная TZ
# ---------------------------------------------------------------------------
COUNTRIES = {
    "US": ("en-US", ["es-US"], "America/New_York"),
    "GB": ("en-GB", [], "Europe/London"),
    "CA": ("en-CA", ["fr-CA"], "America/Toronto"),
    "AU": ("en-AU", [], "Australia/Sydney"),
    "NZ": ("en-NZ", [], "Pacific/Auckland"),
    "IE": ("en-IE", [], "Europe/Dublin"),
    "DE": ("de-DE", [], "Europe/Berlin"),
    "AT": ("de-AT", [], "Europe/Vienna"),
    "CH": ("de-CH", ["fr-CH", "it-CH"], "Europe/Zurich"),
    "FR": ("fr-FR", [], "Europe/Paris"),
    "BE": ("nl-BE", ["fr-BE", "de-BE"], "Europe/Brussels"),
    "NL": ("nl-NL", [], "Europe/Amsterdam"),
    "LU": ("fr-LU", ["de-LU"], "Europe/Luxembourg"),
    "ES": ("es-ES", ["ca-ES"], "Europe/Madrid"),
    "PT": ("pt-PT", [], "Europe/Lisbon"),
    "IT": ("it-IT", [], "Europe/Rome"),
    "GR": ("el-GR", [], "Europe/Athens"),
    "CY": ("el-CY", ["tr-CY"], "Asia/Nicosia"),
    "MT": ("mt-MT", ["en-MT"], "Europe/Malta"),
    "SE": ("sv-SE", [], "Europe/Stockholm"),
    "NO": ("nb-NO", [], "Europe/Oslo"),
    "DK": ("da-DK", [], "Europe/Copenhagen"),
    "FI": ("fi-FI", ["sv-FI"], "Europe/Helsinki"),
    "IS": ("is-IS", [], "Atlantic/Reykjavik"),
    "EE": ("et-EE", [], "Europe/Tallinn"),
    "LV": ("lv-LV", [], "Europe/Riga"),
    "LT": ("lt-LT", [], "Europe/Vilnius"),
    "PL": ("pl-PL", [], "Europe/Warsaw"),
    "CZ": ("cs-CZ", [], "Europe/Prague"),
    "SK": ("sk-SK", [], "Europe/Bratislava"),
    "HU": ("hu-HU", [], "Europe/Budapest"),
    "RO": ("ro-RO", [], "Europe/Bucharest"),
    "BG": ("bg-BG", [], "Europe/Sofia"),
    "HR": ("hr-HR", [], "Europe/Zagreb"),
    "SI": ("sl-SI", [], "Europe/Ljubljana"),
    "RS": ("sr-RS", [], "Europe/Belgrade"),
    "BA": ("bs-BA", [], "Europe/Sarajevo"),
    "MK": ("mk-MK", [], "Europe/Skopje"),
    "AL": ("sq-AL", [], "Europe/Tirane"),
    "ME": ("sr-ME", [], "Europe/Podgorica"),
    "MD": ("ro-MD", ["ru-MD"], "Europe/Chisinau"),
    "UA": ("uk-UA", ["ru-UA"], "Europe/Kyiv"),
    "BY": ("be-BY", ["ru-BY"], "Europe/Minsk"),
    "RU": ("ru-RU", [], "Europe/Moscow"),
    "KZ": ("kk-KZ", ["ru-KZ"], "Asia/Almaty"),
    "UZ": ("uz-UZ", ["ru-UZ"], "Asia/Tashkent"),
    "KG": ("ky-KG", ["ru-KG"], "Asia/Bishkek"),
    "TJ": ("tg-TJ", ["ru-TJ"], "Asia/Dushanbe"),
    "TM": ("tk-TM", ["ru-TM"], "Asia/Ashgabat"),
    "GE": ("ka-GE", [], "Asia/Tbilisi"),
    "AM": ("hy-AM", [], "Asia/Yerevan"),
    "AZ": ("az-AZ", [], "Asia/Baku"),
    "TR": ("tr-TR", [], "Europe/Istanbul"),
    "IL": ("he-IL", ["en-IL"], "Asia/Jerusalem"),
    "SA": ("ar-SA", [], "Asia/Riyadh"),
    "AE": ("ar-AE", ["en-AE"], "Asia/Dubai"),
    "QA": ("ar-QA", [], "Asia/Qatar"),
    "KW": ("ar-KW", [], "Asia/Kuwait"),
    "BH": ("ar-BH", [], "Asia/Bahrain"),
    "OM": ("ar-OM", [], "Asia/Muscat"),
    "JO": ("ar-JO", [], "Asia/Amman"),
    "LB": ("ar-LB", ["fr-LB"], "Asia/Beirut"),
    "IQ": ("ar-IQ", ["ku-IQ"], "Asia/Baghdad"),
    "IR": ("fa-IR", [], "Asia/Tehran"),
    "AF": ("fa-AF", ["ps-AF"], "Asia/Kabul"),
    "PK": ("ur-PK", ["en-PK"], "Asia/Karachi"),
    "IN": ("en-IN", ["hi-IN"], "Asia/Kolkata"),
    "BD": ("bn-BD", [], "Asia/Dhaka"),
    "LK": ("si-LK", ["ta-LK"], "Asia/Colombo"),
    "NP": ("ne-NP", [], "Asia/Kathmandu"),
    "TH": ("th-TH", [], "Asia/Bangkok"),
    "VN": ("vi-VN", [], "Asia/Ho_Chi_Minh"),
    "KH": ("km-KH", [], "Asia/Phnom_Penh"),
    "LA": ("lo-LA", [], "Asia/Vientiane"),
    "MM": ("my-MM", [], "Asia/Yangon"),
    "MY": ("ms-MY", ["en-MY"], "Asia/Kuala_Lumpur"),
    "SG": ("en-SG", ["zh-SG", "ms-SG"], "Asia/Singapore"),
    "ID": ("id-ID", [], "Asia/Jakarta"),
    "PH": ("fil-PH", ["en-PH"], "Asia/Manila"),
    "CN": ("zh-CN", [], "Asia/Shanghai"),
    "HK": ("zh-HK", ["en-HK"], "Asia/Hong_Kong"),
    "TW": ("zh-TW", [], "Asia/Taipei"),
    "MO": ("zh-MO", ["pt-MO"], "Asia/Macau"),
    "JP": ("ja-JP", [], "Asia/Tokyo"),
    "KR": ("ko-KR", [], "Asia/Seoul"),
    "MN": ("mn-MN", [], "Asia/Ulaanbaatar"),
    "MX": ("es-MX", [], "America/Mexico_City"),
    "BR": ("pt-BR", [], "America/Sao_Paulo"),
    "AR": ("es-AR", [], "America/Argentina/Buenos_Aires"),
    "CL": ("es-CL", [], "America/Santiago"),
    "CO": ("es-CO", [], "America/Bogota"),
    "PE": ("es-PE", [], "America/Lima"),
    "VE": ("es-VE", [], "America/Caracas"),
    "EC": ("es-EC", [], "America/Guayaquil"),
    "UY": ("es-UY", [], "America/Montevideo"),
    "PY": ("es-PY", ["gn-PY"], "America/Asuncion"),
    "BO": ("es-BO", [], "America/La_Paz"),
    "CR": ("es-CR", [], "America/Costa_Rica"),
    "PA": ("es-PA", [], "America/Panama"),
    "GT": ("es-GT", [], "America/Guatemala"),
    "DO": ("es-DO", [], "America/Santo_Domingo"),
    "PR": ("es-PR", ["en-PR"], "America/Puerto_Rico"),
    "CU": ("es-CU", [], "America/Havana"),
    "ZA": ("en-ZA", ["af-ZA", "zu-ZA"], "Africa/Johannesburg"),
    "NG": ("en-NG", ["ha-NG", "ig-NG", "yo-NG"], "Africa/Lagos"),
    "KE": ("sw-KE", ["en-KE"], "Africa/Nairobi"),
    "EG": ("ar-EG", [], "Africa/Cairo"),
    "MA": ("ar-MA", ["fr-MA"], "Africa/Casablanca"),
    "DZ": ("ar-DZ", ["fr-DZ"], "Africa/Algiers"),
    "TN": ("ar-TN", ["fr-TN"], "Africa/Tunis"),
    "LY": ("ar-LY", [], "Africa/Tripoli"),
    "GH": ("en-GH", [], "Africa/Accra"),
    "ET": ("am-ET", [], "Africa/Addis_Ababa"),
    "TZ": ("sw-TZ", ["en-TZ"], "Africa/Dar_es_Salaam"),
    "UG": ("en-UG", ["sw-UG"], "Africa/Kampala"),
    "SN": ("fr-SN", ["wo-SN"], "Africa/Dakar"),
    "CI": ("fr-CI", [], "Africa/Abidjan"),
    "CM": ("fr-CM", ["en-CM"], "Africa/Douala"),
    "AO": ("pt-AO", [], "Africa/Luanda"),
    "MZ": ("pt-MZ", [], "Africa/Maputo"),
    "ZW": ("en-ZW", ["sn-ZW"], "Africa/Harare"),
}

COUNTRY_NAMES = {
    "US": "США", "GB": "Великобритания", "CA": "Канада", "AU": "Австралия",
    "NZ": "Новая Зеландия", "IE": "Ирландия", "DE": "Германия", "AT": "Австрия",
    "CH": "Швейцария", "FR": "Франция", "BE": "Бельгия", "NL": "Нидерланды",
    "LU": "Люксембург", "ES": "Испания", "PT": "Португалия", "IT": "Италия",
    "GR": "Греция", "CY": "Кипр", "MT": "Мальта", "SE": "Швеция", "NO": "Норвегия",
    "DK": "Дания", "FI": "Финляндия", "IS": "Исландия", "EE": "Эстония",
    "LV": "Латвия", "LT": "Литва", "PL": "Польша", "CZ": "Чехия", "SK": "Словакия",
    "HU": "Венгрия", "RO": "Румыния", "BG": "Болгария", "HR": "Хорватия",
    "SI": "Словения", "RS": "Сербия", "BA": "Босния", "MK": "Сев. Македония",
    "AL": "Албания", "ME": "Черногория", "MD": "Молдавия", "UA": "Украина",
    "BY": "Беларусь", "RU": "Россия", "KZ": "Казахстан", "UZ": "Узбекистан",
    "KG": "Киргизия", "TJ": "Таджикистан", "TM": "Туркменистан", "GE": "Грузия",
    "AM": "Армения", "AZ": "Азербайджан", "TR": "Турция", "IL": "Израиль",
    "SA": "Саудовская Аравия", "AE": "ОАЭ", "QA": "Катар", "KW": "Кувейт",
    "BH": "Бахрейн", "OM": "Оман", "JO": "Иордания", "LB": "Ливан", "IQ": "Ирак",
    "IR": "Иран", "AF": "Афганистан", "PK": "Пакистан", "IN": "Индия",
    "BD": "Бангладеш", "LK": "Шри-Ланка", "NP": "Непал", "TH": "Таиланд",
    "VN": "Вьетнам", "KH": "Камбоджа", "LA": "Лаос", "MM": "Мьянма",
    "MY": "Малайзия", "SG": "Сингапур", "ID": "Индонезия", "PH": "Филиппины",
    "CN": "Китай", "HK": "Гонконг", "TW": "Тайвань", "MO": "Макао", "JP": "Япония",
    "KR": "Южная Корея", "MN": "Монголия", "MX": "Мексика", "BR": "Бразилия",
    "AR": "Аргентина", "CL": "Чили", "CO": "Колумбия", "PE": "Перу",
    "VE": "Венесуэла", "EC": "Эквадор", "UY": "Уругвай", "PY": "Парагвай",
    "BO": "Боливия", "CR": "Коста-Рика", "PA": "Панама", "GT": "Гватемала",
    "DO": "Доминикана", "PR": "Пуэрто-Рико", "CU": "Куба", "ZA": "ЮАР",
    "NG": "Нигерия", "KE": "Кения", "EG": "Египет", "MA": "Марокко",
    "DZ": "Алжир", "TN": "Тунис", "LY": "Ливия", "GH": "Гана", "ET": "Эфиопия",
    "TZ": "Танзания", "UG": "Уганда", "SN": "Сенегал", "CI": "Кот-д’Ивуар",
    "CM": "Камерун", "AO": "Ангола", "MZ": "Мозамбик", "ZW": "Зимбабве",
}


def log(msg: str) -> None:
    line = f"{time.strftime('%H:%M:%S')}  {msg}"
    print(line, flush=True)
    try:
        os.makedirs(STATE_DIR, exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


# ---------------------------------------------------------------------------
# гео
# ---------------------------------------------------------------------------
def fmt_asn(num, isp: str = "") -> str:
    if not num:
        return ""
    s = str(num).strip()
    if s.isdigit():
        s = "AS" + s
    return (s + (" " + isp if isp else "")).strip()


PROVIDERS = [
    (
        "ipwho.is",
        "https://ipwho.is/?fields=ip,success,country,country_code,region,city,timezone,connection",
        lambda d: {
            "ip": d["ip"],
            "country": d.get("country_code") or "",
            "country_name": d.get("country") or "",
            "region": d.get("region") or "",
            "city": d.get("city") or "",
            "timezone": (d.get("timezone") or {}).get("id") or "",
            "asn": fmt_asn(
                (d.get("connection") or {}).get("asn"),
                (d.get("connection") or {}).get("isp") or "",
            ),
        }
        if d.get("ip") and d.get("success") is not False
        else None,
    ),
    (
        "ipapi.co",
        "https://ipapi.co/json/",
        lambda d: {
            "ip": d["ip"],
            "country": d.get("country_code") or "",
            "country_name": d.get("country_name") or "",
            "region": d.get("region") or "",
            "city": d.get("city") or "",
            "timezone": d.get("timezone") or "",
            "asn": d.get("asn") or "",
        }
        if d.get("ip") and not d.get("error")
        else None,
    ),
    (
        "ipinfo.io",
        "https://ipinfo.io/json",
        lambda d: {
            "ip": d["ip"],
            "country": d.get("country") or "",
            "country_name": "",
            "region": d.get("region") or "",
            "city": d.get("city") or "",
            "timezone": d.get("timezone") or "",
            "asn": d.get("org") or "",
        }
        if d.get("ip")
        else None,
    ),
    (
        "api.ip.sb",
        "https://api.ip.sb/geoip",
        lambda d: {
            "ip": d["ip"],
            "country": d.get("country_code") or "",
            "country_name": d.get("country") or "",
            "region": d.get("region") or "",
            "city": d.get("city") or "",
            "timezone": d.get("timezone") or "",
            "asn": fmt_asn(d.get("asn"), d.get("isp") or ""),
        }
        if d.get("ip")
        else None,
    ),
]


def lookup_geo() -> dict:
    errors = []
    for name, url, parse in PROVIDERS:
        try:
            req = urllib.request.Request(url, headers={"accept": "application/json", "user-agent": "iplocale/1.0"})
            with urllib.request.urlopen(req, timeout=8) as r:
                data = json.loads(r.read().decode("utf-8", "replace"))
            g = parse(data)
            if not g or not g.get("country"):
                raise ValueError("нет страны в ответе")
            g["country"] = g["country"].upper()
            g["provider"] = name
            g["ts"] = int(time.time())
            return g
        except Exception as e:  # noqa: BLE001
            errors.append(f"{name}: {e}")
    raise RuntimeError("гео не определилось — " + "; ".join(errors))


def accept_language(langs: list[str]) -> str:
    """Собирает строку так же, как её строит Chrome."""
    seen: set[str] = set()
    parts: list[str] = []

    def add(tag: str, q: float | None = None) -> None:
        if not tag or tag.lower() in seen:
            return
        seen.add(tag.lower())
        parts.append(tag if q is None else f"{tag};q={q:.1f}")

    primary = langs[0]
    base = primary.split("-")[0]
    add(primary)
    if base != primary:
        add(base, 0.9)

    def is_en(t: str) -> bool:
        return t.lower().startswith("en")

    q = 0.8
    if not is_en(primary):
        add("en-US", q)
        add("en", max(0.5, q - 0.1))
        q = max(0.5, q - 0.2)
    for t in langs[1:]:
        if is_en(t) and not is_en(primary):
            continue
        if q < 0.4:
            break
        add(t, q)
        q -= 0.1
    return ",".join(parts)


def valid_timezone(tz: str) -> bool:
    if not tz:
        return False
    try:  # грубая проверка без zoneinfo-базы (Windows её не всегда имеет)
        import zoneinfo

        zoneinfo.ZoneInfo(tz)
        return True
    except Exception:  # noqa: BLE001
        # Windows без tzdata: проверяем по списку из Chrome-совместимых
        try:
            from zoneinfo import available_timezones

            return tz in available_timezones()
        except Exception:  # noqa: BLE001
            return "/" in tz or tz in ("UTC", "GMT")


def build_profile(geo: dict, manual_tz: str | None, manual_locale: str | None) -> dict:
    if manual_tz:
        langs = [manual_locale or "en-US"]
        if not langs[0].lower().startswith("en"):
            langs.append("en-US")
        return {
            "timezone": manual_tz,
            "locale": langs[0],
            "languages": langs,
            "nav_languages": ",".join(langs),
            "accept_language": accept_language(langs),
            "source": "manual",
        }
    cc = geo.get("country") or ""
    lang, alts, fallback_tz = COUNTRIES.get(cc, ("en-US", [], "UTC"))
    langs = [lang, *alts]
    tz = geo.get("timezone") or ""
    if not valid_timezone(tz):
        tz = fallback_tz
    # navigator.languages у настоящего Chrome — голые теги, q-значения только в заголовке
    nav = [lang, lang.split("-")[0]] if "-" in lang else [lang]
    if not lang.lower().startswith("en"):
        nav += ["en-US", "en"]
    nav += [a for a in alts if a not in nav]
    return {
        "timezone": tz,
        "locale": lang,
        "languages": langs,
        "nav_languages": ",".join(dict.fromkeys(nav)),
        "accept_language": accept_language(langs),
        "source": geo.get("provider") or "geo",
    }


# ---------------------------------------------------------------------------
# минимальный websocket-клиент (RFC 6455), чтобы не тащить зависимости
# ---------------------------------------------------------------------------
class WS:
    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        self.r = reader
        self.w = writer

    @classmethod
    async def connect(cls, url: str) -> "WS":
        assert url.startswith("ws://")
        rest = url[len("ws://") :]
        hostport, _, path = rest.partition("/")
        path = "/" + path
        host, _, port_s = hostport.partition(":")
        port = int(port_s or 80)
        reader, writer = await asyncio.open_connection(host, port)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {hostport}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n"
        )
        writer.write(req.encode())
        await writer.drain()
        status = await reader.readline()
        if b"101" not in status:
            raise RuntimeError(f"ws handshake failed: {status!r}")
        while True:
            line = await reader.readline()
            if line in (b"\r\n", b"\n", b""):
                break
        return cls(reader, writer)

    async def send_text(self, text: str) -> None:
        payload = text.encode()
        header = bytearray([0x81])
        n = len(payload)
        if n < 126:
            header.append(0x80 | n)
        elif n < (1 << 16):
            header.append(0x80 | 126)
            header += struct.pack(">H", n)
        else:
            header.append(0x80 | 127)
            header += struct.pack(">Q", n)
        mask = os.urandom(4)
        header += mask
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.w.write(bytes(header) + masked)
        await self.w.drain()

    async def recv_text(self) -> str | None:
        buf = bytearray()
        while True:
            head = await self.r.readexactly(2)
            fin = head[0] & 0x80
            opcode = head[0] & 0x0F
            masked = head[1] & 0x80
            ln = head[1] & 0x7F
            if ln == 126:
                ln = struct.unpack(">H", await self.r.readexactly(2))[0]
            elif ln == 127:
                ln = struct.unpack(">Q", await self.r.readexactly(8))[0]
            mask = await self.r.readexactly(4) if masked else None
            data = await self.r.readexactly(ln)
            if mask:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            if opcode == 0x8:  # close
                return None
            if opcode == 0x9:  # ping
                continue
            buf += data
            if fin:
                return buf.decode("utf-8", "replace")

    def close(self) -> None:
        try:
            self.w.close()
        except Exception:  # noqa: BLE001
            pass


# ---------------------------------------------------------------------------
# CDP поверх websocket
# ---------------------------------------------------------------------------
class CDP:
    def __init__(self, ws: WS):
        self.ws = ws
        self._id = 0
        self._pending: dict[int, asyncio.Future] = {}
        self.on_event = None
        self.closed = False

    async def pump(self) -> None:
        try:
            while True:
                text = await self.ws.recv_text()
                if text is None:
                    break
                msg = json.loads(text)
                if "id" in msg:
                    fut = self._pending.pop(msg["id"], None)
                    if fut and not fut.done():
                        if "error" in msg:
                            fut.set_exception(
                                RuntimeError(f"{msg['error'].get('message')} ({msg['error'].get('code')})")
                            )
                        else:
                            fut.set_result(msg.get("result") or {})
                elif self.on_event:
                    asyncio.create_task(self.on_event(msg.get("method"), msg.get("params") or {}, msg.get("sessionId")))
        except Exception:  # noqa: BLE001
            pass
        finally:
            self.closed = True
            for fut in self._pending.values():
                if not fut.done():
                    fut.set_exception(RuntimeError("cdp closed"))

    async def cmd(self, method: str, params: dict | None = None, session: str | None = None) -> dict:
        self._id += 1
        mid = self._id
        fut = asyncio.get_event_loop().create_future()
        self._pending[mid] = fut
        msg = {"id": mid, "method": method, "params": params or {}}
        if session:
            msg["sessionId"] = session
        await self.ws.send_text(json.dumps(msg))
        return await fut


def http_json(url: str, timeout: float = 2.0) -> dict:
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read().decode())


SESSION_PATH = os.path.join(STATE_DIR, "session.json")
PREFS_PATH = os.path.join(STATE_DIR, "prefs.json")


def load_prefs() -> dict:
    try:
        with open(PREFS_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return {}


def save_prefs(data: dict) -> None:
    try:
        os.makedirs(STATE_DIR, exist_ok=True)
        with open(PREFS_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
    except Exception:  # noqa: BLE001
        pass



def load_session() -> dict | None:
    try:
        with open(SESSION_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return None


def save_session(data: dict) -> None:
    try:
        os.makedirs(STATE_DIR, exist_ok=True)
        with open(SESSION_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
    except Exception:  # noqa: BLE001
        pass


def clear_session() -> None:
    try:
        os.remove(SESSION_PATH)
    except Exception:  # noqa: BLE001
        pass


def port_alive(port: int | None) -> bool:
    if not port:
        return False
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1.0) as r:
            return r.status == 200
    except Exception:  # noqa: BLE001
        return False


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def find_chrome() -> str:
    candidates = [
        os.path.join(os.environ.get("PROGRAMFILES(X86)", ""), r"Google\Chrome\Application\chrome.exe"),
        os.path.join(os.environ.get("PROGRAMFILES", ""), r"Google\Chrome\Application\chrome.exe"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), r"Google\Chrome\Application\chrome.exe"),
        os.path.join(os.environ.get("PROGRAMFILES(X86)", ""), r"Microsoft\Edge\Application\msedge.exe"),
        os.path.join(os.environ.get("PROGRAMFILES", ""), r"Microsoft\Edge\Application\msedge.exe"),
    ]
    for c in candidates:
        if c and os.path.exists(c):
            return c
    raise RuntimeError("chrome.exe не найден")


# ---------------------------------------------------------------------------
# агент
# ---------------------------------------------------------------------------
class Agent:
    def __init__(self, port: int, profile: dict, geo: dict | None = None):
        self.port = port
        self.profile = profile
        self.geo = geo or {}
        self.enabled = True
        self.error: str | None = None
        self.ext_dir: str | None = None
        self.ext_loaded = False
        self.cdp: CDP | None = None
        self.sessions: dict[str, str] = {}
        self.urls: dict[str, str] = {}
        self.ua: dict | None = None
        self.applied: dict[str, dict] = {}
        self._inflight: set[str] = set()

    # ---- снимок настоящего UA/UA-CH (один раз на браузер)
    async def grab_ua(self, session: str) -> dict:
        if self.ua:
            return self.ua
        expr = """(() => (async () => {
          const n = navigator;
          const out = { userAgent: n.userAgent, platform: n.platform || '', metadata: null };
          try {
            const m = await n.userAgentData.getHighEntropyValues([
              'architecture','bitness','brands','fullVersionList','mobile','model',
              'platform','platformVersion','wow64'
            ]);
            out.metadata = {
              brands: m.brands || undefined,
              fullVersionList: m.fullVersionList || undefined,
              platform: m.platform || undefined,
              platformVersion: m.platformVersion || undefined,
              architecture: m.architecture || undefined,
              model: m.model || '',
              mobile: typeof m.mobile === 'boolean' ? m.mobile : undefined,
              bitness: m.bitness || undefined,
              wow64: typeof m.wow64 === 'boolean' ? m.wow64 : undefined
            };
          } catch (e) {}
          return JSON.stringify(out);
        })())()"""
        r = await self.cdp.cmd(
            "Runtime.evaluate",
            {"expression": expr, "awaitPromise": True, "returnByValue": True},
            session,
        )
        val = (r.get("result") or {}).get("value")
        self.ua = json.loads(val) if val else None
        return self.ua or {}

    async def apply(self, session: str, target_id: str) -> None:
        p = self.profile
        sig = f"{p['timezone']}|{p['locale']}|{p['nav_languages']}"
        prev = self.applied.get(target_id)
        if prev and prev.get("sig") == sig:
            return  # уже стоит, повторные команды Chrome отвергает
        ok: dict = {"sig": sig}
        if prev:
            # сменился профиль: старую подмену надо снять, иначе Chrome скажет
            # "Another locale override is already in effect"
            for m in ("Emulation.setTimezoneOverride", "Emulation.setLocaleOverride"):
                try:
                    await self.cdp.cmd(m, {"timezoneId": ""} if "Timezone" in m else {"locale": ""}, session)
                except Exception:  # noqa: BLE001
                    pass
        for method, params, key in (
            ("Emulation.setTimezoneOverride", {"timezoneId": p["timezone"]}, "tz"),
            ("Emulation.setLocaleOverride", {"locale": p["locale"]}, "locale"),
        ):
            try:
                await self.cdp.cmd(method, params, session)
                ok[key] = True
            except Exception as e:  # noqa: BLE001
                msg = str(e)
                if "already in effect" in msg:
                    # воркер в том же процессе наследует подмену — это нормальный
                    # ответ, значение уже нужное
                    ok[key] = True
                else:
                    ok[key] = f"ERR {msg}"
                    log(f"  {method}: {e}")

        # язык: navigator.language(s) — голые теги, заголовок Accept-Language — с q
        ua = await self.grab_ua(session)
        if ua:
            params = {
                "userAgent": ua.get("userAgent") or "",
                "acceptLanguage": p["nav_languages"],
                "platform": ua.get("platform") or "",
            }
            if ua.get("metadata"):
                params["userAgentMetadata"] = ua["metadata"]
            try:
                await self.cdp.cmd("Emulation.setUserAgentOverride", params, session)
                ok["ua"] = True
            except Exception as e:  # noqa: BLE001
                ok["ua"] = f"ERR {e}"
                log(f"  setUserAgentOverride: {e}")

        # сеть: настоящий Chrome всегда шлёт q-значения в заголовке
        try:
            await self.cdp.cmd("Network.enable", {}, session)
            await self.cdp.cmd(
                "Network.setExtraHTTPHeaders",
                {"headers": {"Accept-Language": p["accept_language"]}},
                session,
            )
            ok["header"] = True
        except Exception as e:  # noqa: BLE001
            ok["header"] = f"ERR {e}"
            log(f"  setExtraHTTPHeaders: {e}")

        self.applied[target_id] = ok

    async def attach_page(self, target_id: str, url: str = "") -> None:
        if not self.enabled:
            return
        if target_id in self.sessions or target_id in self._inflight:
            return
        self._inflight.add(target_id)
        try:
            r = await self.cdp.cmd("Target.attachToTarget", {"targetId": target_id, "flatten": True})
            sid = r["sessionId"]
        except Exception as e:  # noqa: BLE001
            log(f"  attach {target_id[:8]}: {e}")
            self._inflight.discard(target_id)
            return
        self.sessions[target_id] = sid
        self.urls[target_id] = url
        self._inflight.discard(target_id)
        try:
            await self.cdp.cmd(
                "Target.setAutoAttach",
                {"autoAttach": True, "waitForDebuggerOnStart": True, "flatten": True},
                sid,
            )
        except Exception as e:  # noqa: BLE001
            log(f"  setAutoAttach: {e}")
        await self.apply(sid, target_id)
        short = url.replace("https://", "").replace("http://", "")[:48] or target_id[:8]
        log(f"  вкладка: {short}  → {self.profile['timezone']} / {self.profile['locale']}")

    async def on_event(self, method: str, params: dict, session: str | None) -> None:
        try:
            if method == "Target.targetCreated":
                info = params.get("targetInfo") or {}
                if info.get("type") == "page":
                    await self.attach_page(info["targetId"], info.get("url") or "")
            elif method == "Target.targetInfoChanged":
                info = params.get("targetInfo") or {}
                tid = info.get("targetId")
                url = info.get("url") or ""
                if tid in self.sessions and info.get("type") == "page":
                    self.urls[tid] = url
                    # навигация могла прийти в новый процесс — переставляем на всякий случай
                    if self.enabled:
                        await self.apply(self.sessions[tid], tid)
                elif self.enabled and info.get("type") == "page" and url.startswith("http"):
                    # вкладку пропустили (например, включили позже) — цепляем сейчас
                    await self.attach_page(tid, url)
            elif method == "Target.attachedToTarget":
                child = params.get("sessionId")
                if not child:
                    return
                if self.enabled:
                    await self.apply(child, (params.get("targetInfo") or {}).get("targetId", "child"))
                if params.get("waitingForDebugger"):
                    # отпускаем воркер в любом случае, иначе он повиснет
                    try:
                        await self.cdp.cmd("Runtime.runIfWaitingForDebugger", {}, child)
                    except Exception:  # noqa: BLE001
                        pass
            elif method in ("Target.detachedFromTarget", "Target.targetDestroyed"):
                tid = params.get("targetId") or ""
                self.sessions.pop(tid, None)
                self.applied.pop(tid, None)
                self.urls.pop(tid, None)
        except Exception as e:  # noqa: BLE001
            log(f"  event {method}: {e}")

    async def serve(self) -> None:
        ver = await asyncio.to_thread(http_json, f"http://127.0.0.1:{self.port}/json/version")
        ws = await WS.connect(ver["webSocketDebuggerUrl"])
        self.cdp = CDP(ws)
        self.cdp.on_event = self.on_event
        self.ext_loaded = False
        asyncio.create_task(self.cdp.pump())
        await self.cdp.cmd("Target.setDiscoverTargets", {"discover": True})
        await self.load_extension()
        # события targetCreated приходят и на уже открытые вкладки — отдельный
        # обход getTargets не нужен и приводил бы к двум сессиям на одну вкладку
        await asyncio.sleep(0.8)
        log(
            f"агент подключён, вкладок под контролем: {len(self.sessions)}"
            f"{'' if self.enabled else ' (выключено)'}"
        )
        while not self.cdp.closed:
            await asyncio.sleep(0.5)

    async def load_extension(self) -> None:
        """Ставит расширение-пульт в этот профиль через CDP (Chrome 137+ не
        принимает --load-extension на брендированных сборках)."""
        if not self.ext_dir or self.ext_loaded or self.cdp is None:
            return
        try:
            r = await self.cdp.cmd("Extensions.loadUnpacked", {"path": self.ext_dir})
            self.ext_loaded = True
            log(f"расширение-пульт установлено (id {r.get('id')}) — закрепите его на панели Chrome")
        except Exception as e:  # noqa: BLE001
            msg = str(e)
            if any(w in msg.lower() for w in ("already", "duplicate", "exists")):
                self.ext_loaded = True
                log("расширение-пульт уже установлено")
            else:
                log(f"расширение-пульт не загрузилось: {msg}")
                log("  поставьте вручную: chrome://extensions → Режим разработчика →")
                log("  «Загрузить распакованное» → " + self.ext_dir)

    async def detach_all(self) -> None:
        for _tid, sid in list(self.sessions.items()):
            try:
                await self.cdp.cmd("Target.detachFromTarget", {"sessionId": sid})
            except Exception:  # noqa: BLE001
                pass
        self.sessions.clear()
        self.applied.clear()
        self.urls.clear()

    async def set_enabled(self, on: bool) -> dict:
        self.enabled = bool(on)
        save_prefs({**load_prefs(), "enabled": self.enabled})
        if self.cdp is None:
            return self.snapshot()
        if not self.enabled:
            await self.detach_all()
            self.error = None
            log("выключено — вкладки видят настоящие пояс и язык")
        else:
            try:
                t = await self.cdp.cmd("Target.getTargets")
                for info in t.get("targetInfos") or []:
                    if info.get("type") != "page":
                        continue
                    url = info.get("url") or ""
                    if url.startswith(("chrome://", "chrome-extension://", "devtools://")):
                        continue
                    await self.attach_page(info["targetId"], url)
                self.error = None
                log(f"включено — вкладок под контролем: {len(self.sessions)}")
            except Exception as e:  # noqa: BLE001
                self.error = str(e)
        return self.snapshot()

    async def refresh_geo(self) -> dict:
        try:
            geo = await asyncio.to_thread(lookup_geo)
        except Exception as e:  # noqa: BLE001
            self.error = f"гео: {e}"
            return self.snapshot()
        old = ((self.profile or {}).get("timezone"), (self.profile or {}).get("locale"))
        self.geo = geo
        self.profile = build_profile(geo, None, None)
        self.error = None
        new = (self.profile.get("timezone"), self.profile.get("locale"))
        if new != old:
            log(f"IP {geo['ip']} {geo['country']} → {new[0]} / {new[1]}")
            if self.enabled:
                await self.reapply_all()
        return self.snapshot()

    def snapshot(self) -> dict:
        g = self.geo or {}
        p = self.profile or {}
        age = ""
        if g.get("ts"):
            mins = max(0, int((time.time() - g["ts"]) / 60))
            age = "только что" if mins < 1 else (f"{mins} мин назад" if mins < 60 else f"{mins // 60} ч назад")
        cc = g.get("country") or ""
        return {
            "enabled": bool(self.enabled),
            "ip": g.get("ip") or "",
            "country": cc,
            "countryName": g.get("country_name") or COUNTRY_NAMES.get(cc, ""),
            "city": g.get("city") or g.get("region") or "",
            "asn": g.get("asn") or "",
            "provider": g.get("provider") or "",
            "age": age,
            "timezone": p.get("timezone") or "",
            "locale": p.get("locale") or "",
            "languages": [x for x in (p.get("nav_languages") or "").split(",") if x],
            "acceptLanguage": p.get("accept_language") or "",
            "tabs": sum(1 for u in self.urls.values() if u.startswith("http")),
            "error": self.error,
        }

    async def reapply_all(self) -> None:
        for tid, sid in list(self.sessions.items()):
            try:
                await self.apply(sid, tid)
            except Exception:  # noqa: BLE001
                pass


# ---------------------------------------------------------------------------
# локальный пульт для расширения: 127.0.0.1 + токен
# ---------------------------------------------------------------------------
class ControlServer:
    def __init__(self, agent: Agent, loop: asyncio.AbstractEventLoop, token: str):
        self.agent = agent
        self.loop = loop
        self.token = token
        self.httpd: ThreadingHTTPServer | None = None

    def start(self) -> int:
        outer = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):  # тишина в консоли
                pass

            def _json(self, obj, code: int = 200) -> None:
                body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("content-type", "application/json; charset=utf-8")
                self.send_header("content-length", str(len(body)))
                self.send_header("cache-control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def do_OPTIONS(self):
                self.send_response(204)
                self.send_header("content-length", "0")
                self.end_headers()

            def do_GET(self):
                u = urllib.parse.urlparse(self.path)
                q = urllib.parse.parse_qs(u.query)
                if q.get("t", [""])[0] != outer.token:
                    return self._json({"error": "bad token"}, 403)
                if u.path == "/state":
                    return self._json(outer.agent.snapshot())
                if u.path == "/toggle":
                    on = q.get("on", ["1"])[0] in ("1", "true", "on")
                    return self._json(outer._run(outer.agent.set_enabled(on)))
                if u.path == "/refresh":
                    return self._json(outer._run(outer.agent.refresh_geo()))
                return self._json({"error": "not found"}, 404)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        return port

    def _run(self, coro) -> dict:
        try:
            return asyncio.run_coroutine_threadsafe(coro, self.loop).result(8)
        except Exception as e:  # noqa: BLE001
            return {"error": str(e)}

    def stop(self) -> None:
        if self.httpd:
            try:
                self.httpd.shutdown()
            except Exception:  # noqa: BLE001
                pass


def write_ext_config(ext_dir: str, base_url: str, token: str) -> None:
    os.makedirs(ext_dir, exist_ok=True)
    with open(os.path.join(ext_dir, "config.json"), "w", encoding="utf-8") as f:
        json.dump({"chrome": base_url, "token": token}, f, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------------------
# проверка «глазами cleanip»
# ---------------------------------------------------------------------------
CHECK_JS = r"""(() => (async () => {
  const read = () => {
    const f = Date.prototype.getTimezoneOffset;
    return {
      timeZone: Intl.DateTimeFormat().resolvedOptions().timeZone,
      offset: new Date().getTimezoneOffset(),
      intlLocale: Intl.DateTimeFormat().resolvedOptions().locale,
      language: navigator.language,
      languages: (navigator.languages || []).join(','),
      fnSource: Function.prototype.toString.call(f),
      fnProps: Object.getOwnPropertyNames(f).join(','),
      fnHasProto: Object.prototype.hasOwnProperty.call(f, 'prototype')
    };
  };
  const page = read();
  const src = 'onmessage=function(){var f=Date.prototype.getTimezoneOffset;postMessage({' +
    'timeZone:Intl.DateTimeFormat().resolvedOptions().timeZone,' +
    'offset:new Date().getTimezoneOffset(),' +
    'intlLocale:Intl.DateTimeFormat().resolvedOptions().locale,' +
    'language:navigator.language,' +
    'languages:(navigator.languages||[]).join(","),' +
    'fnSource:Function.prototype.toString.call(f),' +
    'fnProps:Object.getOwnPropertyNames(f).join(",")});};';
  let worker = null;
  try {
    const w = new Worker(URL.createObjectURL(new Blob([src], { type: 'text/javascript' })));
    worker = await new Promise((res) => {
      const t = setTimeout(() => res({ error: 'timeout' }), 4000);
      w.onmessage = (e) => { clearTimeout(t); res(e.data); };
      w.onerror = () => { clearTimeout(t); res({ error: 'worker error' }); };
      w.postMessage(1);
    });
    w.terminate();
  } catch (e) { worker = { error: String(e) }; }
  return JSON.stringify({ page, worker });
})())()"""


async def run_check(port: int, url: str = "https://example.com/", timeout: float = 25, direct: bool = False, hop: str | None = None) -> dict:
    """Открывает вкладку, ждёт загрузку и снимает показания страницы и воркера.

    direct=False — вкладка сначала пустая, агент успевает её обработать, потом
    навигация (обычный клик по ссылке). direct=True — вкладка сразу с адресом,
    худший случай: документ может создаться раньше, чем мы подключимся.
    """
    ver = await asyncio.to_thread(http_json, f"http://127.0.0.1:{port}/json/version")
    ws = await WS.connect(ver["webSocketDebuggerUrl"])
    cdp = CDP(ws)
    asyncio.create_task(cdp.pump())
    r = await cdp.cmd("Target.createTarget", {"url": url if direct else "about:blank"})
    tid = r["targetId"]
    a = await cdp.cmd("Target.attachToTarget", {"targetId": tid, "flatten": True})
    sid = a["sessionId"]
    if not direct:
        await asyncio.sleep(1.2)
        await cdp.cmd("Page.navigate", {"url": url}, sid)
    started = time.time()
    while True:
        await asyncio.sleep(1.0)
        try:
            rr = await cdp.cmd("Runtime.evaluate", {"expression": "document.readyState", "returnByValue": True}, sid)
            if (rr.get("result") or {}).get("value") == "complete":
                break
        except Exception:  # noqa: BLE001
            pass
        if time.time() - started > timeout:
            break
    try:
        rr = await cdp.cmd(
            "Runtime.evaluate",
            {"expression": CHECK_JS, "awaitPromise": True, "returnByValue": True},
            sid,
        )
        data = json.loads((rr.get("result") or {}).get("value") or "{}")
    except Exception as e:  # noqa: BLE001
        data = {"error": str(e)}

    if hop:
        # переход на другой сайт: меняется процесс, подмена должна переехать сама
        try:
            await cdp.cmd("Page.navigate", {"url": hop}, sid)
            started = time.time()
            while time.time() - started < timeout:
                await asyncio.sleep(0.7)
                rr = await cdp.cmd("Runtime.evaluate", {"expression": "document.readyState", "returnByValue": True}, sid)
                if (rr.get("result") or {}).get("value") == "complete":
                    break
            rr = await cdp.cmd(
                "Runtime.evaluate",
                {
                    "expression": """JSON.stringify({
                      url: location.href,
                      timeZone: Intl.DateTimeFormat().resolvedOptions().timeZone,
                      offset: new Date().getTimezoneOffset(),
                      intlLocale: Intl.DateTimeFormat().resolvedOptions().locale,
                      language: navigator.language,
                      languages: (navigator.languages || []).join(','),
                      fnSource: Function.prototype.toString.call(Date.prototype.getTimezoneOffset)
                    })""",
                    "returnByValue": True,
                },
                sid,
            )
            data["hop"] = json.loads((rr.get("result") or {}).get("value") or "{}")
        except Exception as e:  # noqa: BLE001
            data["hop"] = {"error": str(e)}
    try:
        await cdp.cmd("Target.closeTarget", {"targetId": tid})
    except Exception:  # noqa: BLE001
        pass
    ws.close()
    return data


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
async def amain(args) -> int:
    os.makedirs(STATE_DIR, exist_ok=True)

    geo = None
    if not args.tz:
        log("определяю локацию по IP…")
        try:
            geo = await asyncio.to_thread(lookup_geo)
        except Exception as e:  # noqa: BLE001
            log(f"ОШИБКА гео: {e}")
            if not args.chrome_args:
                log("подсказка: можно задать профиль вручную — --tz Europe/Berlin --locale de-DE")
                return 2
    if geo:
        log(f"IP {geo['ip']}  {geo['country']}  {geo.get('city') or geo.get('region') or ''}  ({geo['provider']})")
    elif args.tz:
        geo = {"country": "", "timezone": args.tz, "provider": "manual", "ip": "—"}

    profile = build_profile(geo, args.tz, args.locale)
    log(f"профиль: TZ {profile['timezone']} | локаль {profile['locale']} | Accept-Language {profile['accept_language']}")

    chrome = args.chrome or find_chrome()
    sess = load_session()
    attach = args.attach_only
    if not attach and sess and port_alive(sess.get("port")):
        log("Chrome уже открыт прошлым запуском — подключаюсь к нему, второй профиль не создаю")
        attach = True
    if args.port:
        port = args.port
    elif attach and sess and sess.get("port"):
        port = int(sess["port"])
    else:
        port = free_port()
    user_dir = (
        args.user_data_dir
        or (sess or {}).get("user_data_dir")
        or os.path.join(STATE_DIR, "chrome-profile")
    )

    if attach:
        if not port_alive(port):
            log(f"Chrome на порту {port} не отвечает — запустите без --attach-only")
            return 3
        proc = None
        log(f"подключено к порту {port}")
    else:
        cmd = [
            chrome,
            f"--remote-debugging-port={port}",
            f"--user-data-dir={user_dir}",
            "--enable-unsafe-extension-debugging",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-features=Translate",
        ]
        if args.start_url:
            cmd += ["--new-window", args.start_url]
        log(f"запускаю {os.path.basename(chrome)}: порт {port}, профиль {user_dir}")
        proc = subprocess.Popen(cmd)
        ok = False
        for _ in range(120):
            try:
                await asyncio.to_thread(http_json, f"http://127.0.0.1:{port}/json/version")
                ok = True
                break
            except Exception:  # noqa: BLE001
                await asyncio.sleep(0.25)
        if not ok:
            log("Chrome не открыл порт отладки")
            return 1
        save_session(
            {
                "port": port,
                "user_data_dir": user_dir,
                "chrome_pid": proc.pid,
                "ts": int(time.time()),
            }
        )

    prefs = load_prefs()
    agent = Agent(port, profile, geo)
    agent.enabled = bool(prefs.get("enabled", True))
    if args.check:
        agent.enabled = True
    agent.ext_dir = args.ext or None

    token = secrets.token_hex(12)
    ctl = ControlServer(agent, asyncio.get_running_loop(), token)
    ctl_port = ctl.start()
    if agent.ext_dir:
        write_ext_config(agent.ext_dir, f"http://127.0.0.1:{ctl_port}", token)
        log(f"пульт: расширение {agent.ext_dir} → http://127.0.0.1:{ctl_port}")
    log("состояние: " + ("включено" if agent.enabled else "выключено (переключатель в расширении)"))

    async def keeper() -> None:
        while True:
            await asyncio.sleep(args.refresh * 60)
            if args.tz:
                continue
            await agent.refresh_geo()

    if args.refresh > 0:
        asyncio.create_task(keeper())

    async def run_forever() -> None:
        while True:
            try:
                await agent.serve()
            except Exception as e:  # noqa: BLE001
                log(f"соединение потеряно: {e}")
            if proc is not None and proc.poll() is not None:
                log("Chrome закрыт — выхожу")
                clear_session()
                return
            if proc is None and not port_alive(port):
                log("Chrome закрыт — выхожу")
                clear_session()
                return
            await asyncio.sleep(1.0)
            log("переподключаюсь…")

    task = asyncio.create_task(run_forever())

    if args.check:
        await asyncio.sleep(2.5)
        data = await run_check(port, args.check_url, direct=args.check_direct, hop=args.hop)
        print(json.dumps(data, ensure_ascii=False, indent=2))
        if proc:
            try:
                proc.terminate()
            except Exception:  # noqa: BLE001
                pass
        task.cancel()
        ctl.stop()
        clear_session()
        return 0

    await task
    ctl.stop()
    return 0


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001
            pass
    ap = argparse.ArgumentParser(description=f"{APP}: таймзона и языки по IP на уровне движка Chrome")
    ap.add_argument("--tz", help="TZ вручную, например Europe/Berlin (иначе по IP)")
    ap.add_argument("--locale", help="локаль вручную, например de-DE")
    ap.add_argument("--port", type=int, help="порт отладки (по умолчанию свободный)")
    ap.add_argument("--attach-only", action="store_true", help="подключиться к уже запущенному Chrome")
    ap.add_argument("--user-data-dir", help="каталог профиля Chrome")
    ap.add_argument("--chrome", help="путь к chrome.exe")
    ap.add_argument("--start-url", help="открыть адрес после запуска")
    ap.add_argument("--refresh", type=float, default=15, help="минут между проверками IP (0 — выкл)")
    ap.add_argument("--check", action="store_true", help="прогнать самопроверку и выйти")
    ap.add_argument("--check-direct", action="store_true", help="проверить худший случай: вкладка сразу с адресом")
    ap.add_argument("--hop", help="после проверки перейти на этот адрес и снять показания ещё раз")
    ap.add_argument("--check-url", default="https://example.com/", help="адрес для самопроверки")
    ap.add_argument("--ext", help="каталог расширения-пульта")
    ap.add_argument("--no-ext", action="store_true", help="не ставить расширение-пульт")
    args = ap.parse_args()
    try:
        return asyncio.run(amain(args))
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
