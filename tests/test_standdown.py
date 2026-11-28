"""Проверка отступления: сайт в списке исключений — расширение не трогает
ни страницу, ни заголовок Accept-Language."""
import asyncio
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import iplocale as I  # noqa: E402

PORT = 9491
WEB = 8765
PROFILE = os.path.join(os.environ["TEMP"], "iplocale-standdown-" + str(os.getpid()))


async def main() -> None:
    for f in ("report-normal.json", "headers.log"):
        p = os.path.join(HERE, f)
        if os.path.exists(p):
            os.remove(p)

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
        r = await cdp.cmd("Extensions.loadUnpacked", {"path": os.path.join(ROOT, "extension")})
        ext = r["id"]
        print("ext:", ext)
        await asyncio.sleep(4)

        # страница расширения, откуда шлём сообщения (как попап)
        t = await cdp.cmd("Target.createTarget", {"url": f"chrome-extension://{ext}/popup.html"})
        a = await cdp.cmd("Target.attachToTarget", {"targetId": t["targetId"], "flatten": True})
        psid = a["sessionId"]
        await asyncio.sleep(1.5)

        async def ev(expr, sid):
            rr = await cdp.cmd("Runtime.evaluate",
                               {"expression": expr, "awaitPromise": True, "returnByValue": True}, sid)
            if rr.get("exceptionDetails"):
                return "EXC " + str(rr["exceptionDetails"].get("exception", {}).get("description"))[:300]
            return rr["result"].get("value")

        async def check(tag: str):
            tt = await cdp.cmd("Target.createTarget", {"url": f"http://127.0.0.1:{WEB}/test?tag={tag}"})
            aa = await cdp.cmd("Target.attachToTarget", {"targetId": tt["targetId"], "flatten": True})
            sid = aa["sessionId"]
            for _ in range(40):
                await asyncio.sleep(0.5)
                st = await ev("document.readyState", sid)
                if st == "complete":
                    break
            await asyncio.sleep(1.5)
            txt = await ev(
                "JSON.stringify({tz:Intl.DateTimeFormat().resolvedOptions().timeZone,"
                "lang:navigator.language,off:new Date().getTimezoneOffset()})", sid)
            await cdp.cmd("Target.closeTarget", {"targetId": tt["targetId"]})
            return json.loads(txt)

        before = await check("before")
        print("до исключения :", before)

        res = await ev(
            "chrome.runtime.sendMessage({type:'set-standdown', host:'127.0.0.1', on:true})"
            ".then(r=>JSON.stringify(r))", psid)
        print("set-standdown:", res)
        rules = await ev("chrome.declarativeNetRequest.getDynamicRules().then(r=>JSON.stringify(r))", psid)
        print("правила DNR:", rules[:400])

        after = await check("after")
        print("после исключения:", after)

        res2 = await ev(
            "chrome.runtime.sendMessage({type:'set-standdown', host:'127.0.0.1', on:false})"
            ".then(r=>JSON.stringify(r))", psid)
        print("снято:", res2)
        back = await check("back")
        print("снова включено:", back)

        print("\nрегрессия не сломана:", after["tz"] != before["tz"] and before["lang"] != after["lang"])
        print("после снятия вернулось:", back["tz"] == before["tz"])

        hdr = os.path.join(HERE, "headers.log")
        if os.path.exists(hdr):
            print("\n--- Accept-Language по запросам ---")
            for line in open(hdr, encoding="utf-8"):
                d = json.loads(line)
                if d.get("path", "").startswith("/test"):
                    print("  ", d["path"], "->", d["accept-language"])
        ws.close()
    finally:
        chrome.terminate()
        await asyncio.sleep(1.0)


asyncio.run(main())
