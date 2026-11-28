"""Почему вкол не применился: смотрим состояние SW и страницы."""
import asyncio
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import iplocale as I  # noqa: E402

PORT = 9495
WEB = 8765
PROFILE = os.path.join(os.environ["TEMP"], "iplocale-dbg-inject")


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
        ext = r["id"]
        await asyncio.sleep(4)
        tg = await cdp.cmd("Target.getTargets")
        sw = [x for x in tg["targetInfos"] if x.get("url") == f"chrome-extension://{ext}/sw.js"]
        print("sw:", bool(sw))
        if not sw:
            return
        sa = await cdp.cmd("Target.attachToTarget", {"targetId": sw[0]["targetId"], "flatten": True})
        sid = sa["sessionId"]

        async def ev(expr, session=sid):
            rr = await cdp.cmd("Runtime.evaluate",
                               {"expression": expr, "awaitPromise": True, "returnByValue": True}, session)
            if rr.get("exceptionDetails"):
                return "EXC " + str(rr["exceptionDetails"].get("exception", {}).get("description"))[:400]
            return rr["result"].get("value")

        print("state:", await ev("chrome.storage.local.get('st').then(o=>JSON.stringify(o.st&&{enabled:o.st.enabled,standdown:o.st.standdown,profile:o.st.profile,error:o.st.error}))"))
        print("rules:", await ev("chrome.declarativeNetRequest.getDynamicRules().then(r=>JSON.stringify(r.map(x=>({id:x.id,p:x.priority,action:x.action.type}))))"))

        t = await cdp.cmd("Target.createTarget", {"url": f"http://127.0.0.1:{WEB}/test?tag=dbg"})
        a = await cdp.cmd("Target.attachToTarget", {"targetId": t["targetId"], "flatten": True})
        psid = a["sessionId"]
        await asyncio.sleep(3)
        print("\nстраница:", await ev(
            "JSON.stringify({applied:typeof window.__ipLocaleApplied,tz:Intl.DateTimeFormat().resolvedOptions().timeZone,"
            "lang:navigator.language})", psid))
        print("\nручной executeScript из SW:", await ev("""(async () => {
          try {
            const tabs = await chrome.tabs.query({});
            const t = tabs.find(x => (x.url||'').includes('8765'));
            const res = await chrome.scripting.executeScript({
              target: { tabId: t.id, allFrames: true }, world: 'MAIN',
              func: () => ({ probe: 1 })
            });
            return 'ok ' + JSON.stringify(res.map(x => x.result));
          } catch (e) { return 'ERR ' + (e && e.message ? e.message : String(e)); }
        })()"""))
        ws.close()
    finally:
        chrome.terminate()
        await asyncio.sleep(0.8)


asyncio.run(main())
