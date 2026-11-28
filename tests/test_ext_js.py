"""Грузит расширение в чистый Chrome и прогоняет стенд: страница ↔ Worker,
нативность, заголовок."""
import asyncio
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import iplocale as I  # noqa: E402

PORT = 9421
WEB = 8765
PROFILE = os.path.join(os.environ["TEMP"], "iplocale-ext-test-" + str(os.getpid()))


async def main() -> None:
    for p in ("report.json", "report-normal.json", "headers.log"):
        f = os.path.join(HERE, p)
        if os.path.exists(f):
            os.remove(f)

    chrome = subprocess.Popen([
        I.find_chrome(),
        "--headless=new",
        "--window-size=1000,760",
        f"--remote-debugging-port={PORT}",
        "--enable-unsafe-extension-debugging",
        f"--user-data-dir={PROFILE}",
        "--no-first-run",
        "--no-default-browser-check",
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
        print("расширение:", r)
        await asyncio.sleep(4)  # дать SW сходить за гео

        # вкладка создаётся сразу с адресом — худший случай для гонки
        await cdp.cmd("Target.createTarget", {"url": f"http://127.0.0.1:{WEB}/test?tag=normal"})
        for _ in range(60):
            await asyncio.sleep(0.5)
            if os.path.exists(os.path.join(HERE, "report-normal.json")):
                break
        await asyncio.sleep(0.5)
        f = os.path.join(HERE, "report-normal.json")
        if os.path.exists(f):
            d = json.load(open(f, encoding="utf-8"))
            print("\npage  :", d["page"]["timeZone"], "|", d["page"]["offset"], "|",
                  d["page"]["intlLocale"], "|", d["page"]["language"], "|", d["page"]["languages"])
            print("worker:", d["worker"]["timeZone"], "|", d["worker"]["offset"], "|",
                  d["worker"].get("intlLocale"), "|", d["worker"]["language"], "|", d["worker"].get("languages"))
            print("native page  :", d["page"]["fnSource"], "/", d["page"]["fnProps"])
            print("native worker:", d["worker"]["fnSource"], "/", d["worker"]["fnProps"])
            print("dateToString page  :", d["page"]["dateToString"])
            print("dateToString worker:", d["worker"]["dateToString"])
            print("checks:", json.dumps(d["checks"], ensure_ascii=False))
        else:
            print("ОТЧЁТА НЕТ")
        if os.path.exists(os.path.join(HERE, "headers.log")):
            print("\nheaders:")
            print(open(os.path.join(HERE, "headers.log"), encoding="utf-8").read())
        ws.close()
    finally:
        chrome.terminate()
        await asyncio.sleep(0.5)


asyncio.run(main())
