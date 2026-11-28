"""Скриншот попапа расширения — для README репозитория."""
import asyncio
import base64
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import iplocale as I  # noqa: E402

PORT = 9441
PROFILE = os.path.join(os.environ["TEMP"], "iplocale-shot")


async def main() -> None:
    chrome = subprocess.Popen([
        I.find_chrome(), "--headless=new", "--window-size=420,760",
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
        t = await cdp.cmd("Target.createTarget", {"url": f"chrome-extension://{ext}/popup.html"})
        a = await cdp.cmd("Target.attachToTarget", {"targetId": t["targetId"], "flatten": True})
        sid = a["sessionId"]
        await asyncio.sleep(2.5)
        rr = await cdp.cmd("Runtime.evaluate", {
            "expression": "document.body.innerText", "returnByValue": True}, sid)
        print(rr["result"]["value"][:400])
        shot = await cdp.cmd("Page.captureScreenshot", {"format": "png"}, sid)
        raw = base64.b64decode(shot["data"])
        out_dir = os.path.join(ROOT, "docs")
        os.makedirs(out_dir, exist_ok=True)
        try:
            from PIL import Image
            im = Image.open(io.BytesIO(raw))
            w = int(im.width * 0.98)
            im.crop((0, 0, min(w, im.width), min(im.height, 520))).save(os.path.join(out_dir, "popup.png"))
            print("popup.png сохранён", im.size)
        except Exception as e:
            with open(os.path.join(out_dir, "popup.png"), "wb") as f:
                f.write(raw)
            print("сохранён как есть:", e)
        ws.close()
    finally:
        chrome.terminate()
        await asyncio.sleep(0.6)


asyncio.run(main())
