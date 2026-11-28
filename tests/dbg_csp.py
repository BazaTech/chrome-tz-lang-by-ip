"""Диагностика: что именно ломается на странице со строгой CSP."""
import asyncio
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import iplocale as I  # noqa: E402

PORT = 9462
WEB = 8765
PROFILE = os.path.join(os.environ["TEMP"], "iplocale-csp-dbg")


async def main() -> None:
    chrome = subprocess.Popen([
        I.find_chrome(), "--headless=new",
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
        r = await cdp.cmd("Extensions.loadUnpacked", {"path": os.path.join(ROOT, "extension")})
        print("ext:", r["id"])
        await asyncio.sleep(4)
        t = await cdp.cmd("Target.createTarget", {"url": "about:blank"})
        a = await cdp.cmd("Target.attachToTarget", {"targetId": t["targetId"], "flatten": True})
        sid = a["sessionId"]
        await asyncio.sleep(1.0)
        await cdp.cmd("Page.navigate", {"url": f"http://127.0.0.1:{WEB}/csp"}, sid)
        await asyncio.sleep(4)

        async def ev(expr):
            rr = await cdp.cmd("Runtime.evaluate",
                               {"expression": expr, "awaitPromise": True, "returnByValue": True}, sid)
            if rr.get("exceptionDetails"):
                return "EXC " + str(rr["exceptionDetails"].get("exception", {}).get("description"))[:400]
            return rr["result"].get("value")

        print("title:", await ev("document.title"))
        print("__result:", await ev("typeof window.__result === 'undefined' ? 'undefined' : String(window.__result)"))
        print("o:", await ev("document.getElementById('o').textContent"))
        print("createObjectURL:", await ev(
            "(() => { try { return String(URL.createObjectURL(new Blob(['x']))); } catch (e) { return 'ERR ' + e; } })()"))
        print("src:", await ev("Function.prototype.toString.call(URL.createObjectURL)"))
        print("plain worker:", await ev("""(async () => {
          try {
            const u = URL.createObjectURL(new Blob(['self.onmessage=()=>postMessage("plain-ok")']));
            const w = new Worker(u);
            return await new Promise((res) => {
              const t = setTimeout(() => res('timeout'), 3000);
              w.onmessage = (e) => { clearTimeout(t); res(String(e.data)); };
              w.onerror = (e) => { clearTimeout(t); res('onerror'); };
              w.postMessage(1);
            });
          } catch (e) { return 'ERR ' + String(e); }
        })()"""))
        print("worker err detail:", await ev("""(async () => {
          try {
            const src = 'self.onmessage=function(){postMessage(JSON.stringify({tz:Intl.DateTimeFormat().resolvedOptions().timeZone, lang:navigator.language}))}';
            const u = URL.createObjectURL(new Blob([src], {type:'text/javascript'}));
            const w = new Worker(u);
            return await new Promise((res) => {
              const t = setTimeout(() => res('timeout'), 3000);
              w.onmessage = (e) => { clearTimeout(t); res(String(e.data)); };
              w.onerror = (e) => { clearTimeout(t); res('onerror ' + (e.message || '')); };
              w.postMessage(1);
            });
          } catch (e) { return 'ERR ' + String(e); }
        })()"""))
        ws.close()
    finally:
        chrome.terminate()
        await asyncio.sleep(0.8)


asyncio.run(main())
