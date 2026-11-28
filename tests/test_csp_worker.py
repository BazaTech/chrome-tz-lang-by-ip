"""Строгая CSP как у Cloudflare: script-src без blob:, worker-src blob:.
Воркер должен подняться и видеть подменённые значения, а не упасть."""
import asyncio
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import iplocale as I  # noqa: E402

PORT = 9461
WEB = 8765
PROFILE = os.path.join(os.environ["TEMP"], "iplocale-csp-" + str(os.getpid()))


async def main() -> None:
    chrome = subprocess.Popen([
        I.find_chrome(), "--headless=new", "--window-size=900,700",
        f"--remote-debugging-port={PORT}", "--enable-unsafe-extension-debugging",
        f"--user-data-dir={PROFILE}", "--no-first-run", "--no-default-browser-check",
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
        logs = []

        async def on_event(method, params, session=None):
            if method in ("Runtime.consoleAPICalled", "Log.entryAdded", "Runtime.exceptionThrown"):
                logs.append(json.dumps(params, ensure_ascii=False)[:300])

        cdp.on_event = on_event
        r = await cdp.cmd("Extensions.loadUnpacked", {"path": os.path.join(ROOT, "extension")})
        print("ext:", r["id"])
        await asyncio.sleep(4)

        t = await cdp.cmd("Target.createTarget", {"url": "about:blank"})
        a = await cdp.cmd("Target.attachToTarget", {"targetId": t["targetId"], "flatten": True})
        sid = a["sessionId"]
        await asyncio.sleep(1.0)
        await cdp.cmd("Page.navigate", {"url": f"http://127.0.0.1:{WEB}/csp"}, sid)

        for _ in range(20):
            await asyncio.sleep(0.7)
            rr = await cdp.cmd("Runtime.evaluate", {"expression": "document.title", "returnByValue": True}, sid)
            if (rr.get("result") or {}).get("value") == "done":
                break

        async def ev(expr):
            rr = await cdp.cmd("Runtime.evaluate", {"expression": expr, "returnByValue": True}, sid)
            if rr.get("exceptionDetails"):
                return "EXC " + str(rr["exceptionDetails"].get("exception", {}).get("description"))[:200]
            return rr["result"].get("value")

        raw = await ev("window.__result || 'нет результата'")
        print("page :", await ev(
            "JSON.stringify({tz:Intl.DateTimeFormat().resolvedOptions().timeZone,"
            "lang:navigator.language,off:new Date().getTimezoneOffset()})"))
        print("worker:", raw)
        try:
            d = json.loads(raw)
        except Exception:
            d = {}
        ok = d.get("tz") and d.get("tz") != "Asia/Vladivostok" and "error" not in d
        print("\nворкер поднялся под строгой CSP и видит подмену:", bool(ok))
        if logs:
            print("\n--- консоль ---")
            for ln in logs[:10]:
                print(" ", ln)
        ws.close()
    finally:
        chrome.terminate()
        await asyncio.sleep(0.8)


asyncio.run(main())
