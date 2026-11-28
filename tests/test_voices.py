"""Проверка голоса по умолчанию: язык голоса должен совпадать с языком браузера."""
import asyncio
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import iplocale as I  # noqa: E402

PORT = 9451
WEB = 8765
PROFILE = os.path.join(os.environ["TEMP"], "iplocale-voices")

JS = """(async () => {
  const wait = (ms) => new Promise(r => setTimeout(r, ms));
  let v = speechSynthesis.getVoices();
  for (let i = 0; i < 20 && !v.length; i++) { await wait(100); v = speechSynthesis.getVoices(); }
  const list = speechSynthesis.getVoices();
  const def = list.find(x => x.default) || list[0] || null;
  return JSON.stringify({
    lang: navigator.language,
    count: list.length,
    first: list[0] ? {name: list[0].name, lang: list[0].lang, def: list[0].default} : null,
    def: def ? {name: def.name, lang: def.lang, def: def.default} : null,
    langs: list.slice(0, 6).map(x => x.lang),
    instanceofVoice: list[0] ? (list[0] instanceof SpeechSynthesisVoice) : null,
    tag: list[0] ? Object.prototype.toString.call(list[0]) : null
  });
})()"""


async def main() -> None:
    chrome = subprocess.Popen([
        I.find_chrome(), "--window-size=900,700", "--window-position=100,100",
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
        await asyncio.sleep(1.5)
        await cdp.cmd("Page.navigate", {"url": f"http://127.0.0.1:{WEB}/test?tag=voices"}, sid)
        await asyncio.sleep(4)

        rr = await cdp.cmd("Runtime.evaluate", {"expression": JS, "awaitPromise": True, "returnByValue": True}, sid)
        if rr.get("exceptionDetails"):
            print("EXC", rr["exceptionDetails"].get("exception", {}).get("description"))
        else:
            d = json.loads(rr["result"]["value"])
            print(json.dumps(d, ensure_ascii=False, indent=2))
            ok = bool(d["def"]) and str(d["def"]["lang"]).lower().startswith(d["lang"].split("-")[0].lower())
            print("\nголос по умолчанию совпадает с языком браузера:", ok)
        ws.close()
    finally:
        chrome.terminate()
        await asyncio.sleep(0.8)


asyncio.run(main())
