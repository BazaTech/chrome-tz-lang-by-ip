"""Грузит расширение, открывает cleanip, жмёт «Начать проверку», снимает вердикт."""
import asyncio
import base64
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import iplocale as I  # noqa: E402

PORT = 9432
PROFILE = os.path.join(os.environ["TEMP"], "iplocale-cleanip2")
URL = "https://cleanip.io/ru-RU/check#ck-dim-browser"

FIND_BTN = """(() => {
  const norm = s => (s||'').replace(/\\s+/g,' ').trim().toLowerCase();
  const els = [...document.querySelectorAll('button, a, [role=button], div')];
  const hit = els.find(e => norm(e.innerText) === 'начать проверку')
           || els.find(e => norm(e.innerText).includes('начать проверку'));
  if (!hit) return 'null';
  hit.scrollIntoView({block: 'center', inline: 'center'});
  window.scrollBy(0, 0);
  const r = hit.getBoundingClientRect();
  return JSON.stringify({tag: hit.tagName, x: r.left + r.width/2, y: r.top + r.height/2,
                         w: r.width, h: r.height, top: r.top});
})()"""


async def main() -> None:
    chrome = subprocess.Popen([
        I.find_chrome(),
        "--window-size=1100,950",
        "--window-position=70,70",
        f"--remote-debugging-port={PORT}",
        "--enable-unsafe-extension-debugging",
        f"--user-data-dir={PROFILE}",
        "--no-first-run", "--no-default-browser-check",
        "about:blank",
    ])
    try:
        for _ in range(120):
            try:
                I.http_json(f"http://127.0.0.1:{PORT}/json/version")
                break
            except Exception:
                await asyncio.sleep(0.25)
        ver = await asyncio.to_thread(I.http_json, f"http://127.0.0.1:{PORT}/json/version")
        ws = await I.WS.connect(ver["webSocketDebuggerUrl"])
        cdp = I.CDP(ws)
        asyncio.create_task(cdp.pump())
        r = await cdp.cmd("Extensions.loadUnpacked", {"path": os.path.join(ROOT, "extension")})
        print("ext:", r["id"])
        await asyncio.sleep(4)

        t = await cdp.cmd("Target.createTarget", {"url": "about:blank"})
        a = await cdp.cmd("Target.attachToTarget", {"targetId": t["targetId"], "flatten": True})
        sid = a["sessionId"]
        await asyncio.sleep(1.5)
        await cdp.cmd("Page.navigate", {"url": URL}, sid)

        async def ev(expr):
            rr = await cdp.cmd(
                "Runtime.evaluate",
                {"expression": expr, "awaitPromise": True, "returnByValue": True},
                sid,
            )
            if rr.get("exceptionDetails"):
                return "EXC " + str(rr["exceptionDetails"].get("exception", {}).get("description"))[:300]
            return rr["result"].get("value")

        for _ in range(40):
            await asyncio.sleep(1)
            n = await ev("document.body ? document.body.innerText.length : 0")
            if isinstance(n, int) and n > 6000:
                break

        print("visibility:", await ev("document.visibilityState"))
        print("страница:", await ev(
            "JSON.stringify({tz:Intl.DateTimeFormat().resolvedOptions().timeZone,"
            "lang:navigator.language,langs:navigator.languages,"
            "nativesrc:Function.prototype.toString.call(Date.prototype.getTimezoneOffset)})"))

        clicked = False
        for attempt in range(3):
            raw = await ev(FIND_BTN)
            print(f"кнопка[{attempt}]:", raw)
            if not raw or raw == "null":
                break
            b = json.loads(raw)
            await asyncio.sleep(0.4)
            for typ, extra in (
                ("mouseMoved", {}),
                ("mousePressed", {"button": "left", "clickCount": 1}),
                ("mouseReleased", {"button": "left", "clickCount": 1}),
            ):
                await cdp.cmd("Input.dispatchMouseEvent", {"type": typ, "x": b["x"], "y": b["y"], **extra}, sid)
                await asyncio.sleep(0.12)
            await asyncio.sleep(1.5)
            n = await ev("(document.body.innerText.match(/Ожидает/g)||[]).length")
            print("  после клика ожидает =", n)
            if n != 6:
                clicked = True
                break
            await ev("(() => { const e=[...document.querySelectorAll('button')].find(x=>x.innerText.trim().toLowerCase()==='начать проверку'); if(e) e.click(); return 1; })()")
            await asyncio.sleep(1.5)
            n2 = await ev("(document.body.innerText.match(/Ожидает/g)||[]).length")
            print("  после JS-клика ожидает =", n2)
            if n2 != 6:
                clicked = True
                break

        print("запущено:", clicked)
        for i in range(18):
            await asyncio.sleep(4)
            pending = await ev("(document.body.innerText.match(/Ожидает/g)||[]).length")
            print(f"  t+{(i+1)*4}s ожидает={pending}")
            if pending == 0 and i >= 1:
                break

        await asyncio.sleep(1)
        text = await ev("document.body.innerText")
        print("\n===== ВЕРДИКТ =====")
        lines = text.split("\n")
        for i, ln in enumerate(lines):
            low = ln.strip().lower()
            if ("согласовано" in low or "противоречи" in low or low in ("проблема", "внимание", "пройдено")
                    or "голос" in low):
                ctx = " | ".join(x.strip() for x in lines[max(0, i - 1):i + 3] if x.strip())
                print("  " + ctx[:220])
        print("\nполный текст (фрагмент):")
        print(text[:1200])
        shot = await cdp.cmd("Page.captureScreenshot", {"format": "png"}, sid)
        out = os.path.join(HERE, "cleanip-js.png")
        with open(out, "wb") as f:
            f.write(base64.b64decode(shot["data"]))
        print("\nскриншот:", out)
        ws.close()
    finally:
        chrome.terminate()
        await asyncio.sleep(0.8)


asyncio.run(main())
