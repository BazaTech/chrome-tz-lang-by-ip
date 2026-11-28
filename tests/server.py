"""
Локальный стенд, воспроизводящий проверки cleanip по двум пунктам:

  1. Основной поток <-> Worker: timeZone / getTimezoneOffset / Intl locale /
     navigator.language должны совпадать.
  2. Нативность: Date#getTimezoneOffset и соседи должны быть [native code] с
     нетронутыми полями идентичности.

Страница собирает значения, шлёт POST /report, сервер считает вердикт
и пишет report.json.
"""

import json
import os
import re
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
REPORT = os.path.join(HERE, "report.json")
REPORT2 = os.path.join(HERE, "report2.json")
HEADERS_LOG = os.path.join(HERE, "headers.log")

PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>ip-locale stand</title>
<style>
 body{background:#0a0a0c;color:#e8e8ea;font:14px/1.5 ui-monospace,Consolas,monospace;padding:24px}
 h1{font:600 16px/1.4 "Segoe UI",sans-serif;color:#8b8b93}
 pre{background:#131316;border:1px solid #2a2a2e;border-radius:10px;padding:14px;white-space:pre-wrap}
 .ok{color:#31c48d}.bad{color:#ff2d3c}
</style></head><body>
<h1>Стенд: страница &harr; Worker, нативность API</h1>
<pre id="out">считаю…</pre>
<script>
const SRC = `
self.onmessage = function () {
  var f = Date.prototype.getTimezoneOffset;
  self.postMessage({
    timeZone: Intl.DateTimeFormat().resolvedOptions().timeZone,
    offset: new Date().getTimezoneOffset(),
    intlLocale: Intl.DateTimeFormat().resolvedOptions().locale,
    language: navigator.language,
    languages: (navigator.languages || []).join(','),
    fnSource: Function.prototype.toString.call(f),
    fnProps: Object.getOwnPropertyNames(f).join(','),
    fnName: (Object.getOwnPropertyDescriptor(f, 'name') || {}).value,
    fnLen: (Object.getOwnPropertyDescriptor(f, 'length') || {}).value,
    dateToString: new Date(1750000000000).toString(),
    resolved: new Intl.DateTimeFormat().resolvedOptions().timeZone
  });
};`;

function readPage() {
  const f = Date.prototype.getTimezoneOffset;
  const before = Date.prototype.getTimezoneOffset;
  return {
    timeZone: Intl.DateTimeFormat().resolvedOptions().timeZone,
    offset: new Date().getTimezoneOffset(),
    offsetSummer: new Date(Date.UTC(2025, 6, 1, 12)).getTimezoneOffset(),
    offsetWinter: new Date(Date.UTC(2025, 0, 1, 12)).getTimezoneOffset(),
    intlLocale: Intl.DateTimeFormat().resolvedOptions().locale,
    numberLocale: new Intl.NumberFormat().resolvedOptions().locale,
    language: navigator.language,
    languages: (navigator.languages || []).join(','),
    dateToString: new Date(1750000000000).toString(),
    fnSource: Function.prototype.toString.call(f),
    fnProps: Object.getOwnPropertyNames(f).join(','),
    fnName: (Object.getOwnPropertyDescriptor(f, 'name') || {}).value,
    fnLen: (Object.getOwnPropertyDescriptor(f, 'length') || {}).value,
    fnHasProto: Object.prototype.hasOwnProperty.call(f, 'prototype'),
    descHasGet: 'get' in (Object.getOwnPropertyDescriptor(Date.prototype, 'getTimezoneOffset') || {}),
    sameRef: before === Date.prototype.getTimezoneOffset,
    dtzSource: Function.prototype.toString.call(Date.prototype.toLocaleString),
    fmtCtorSource: Function.prototype.toString.call(Intl.DateTimeFormat),
    ua: navigator.userAgent,
    uaPlatform: navigator.platform,
    hardware: navigator.hardwareConcurrency,
    chromeObj: typeof window.chrome,
    webdriver: navigator.webdriver
  };
}

function readWorker() {
  return new Promise((resolve) => {
    let w;
    try {
      w = new Worker(URL.createObjectURL(new Blob([SRC], { type: 'text/javascript' })));
    } catch (e) {
      return resolve({ error: String(e) });
    }
    const t = setTimeout(() => resolve({ error: 'timeout' }), 5000);
    w.onmessage = (e) => { clearTimeout(t); resolve(e.data); try { w.terminate(); } catch (_) {} };
    w.onerror = (e) => { clearTimeout(t); resolve({ error: 'worker error: ' + (e.message || '') }); };
    w.postMessage(1);
  });
}

function verdictPage(page, worker) {
  const native = /\[native code\]/.test(page.fnSource || '')
    && /^length,name$/.test(page.fnProps || '')
    && !page.fnHasProto
    && !page.descHasGet
    && page.sameRef
    && /\[native code\]/.test(page.dtzSource || '')
    && /\[native code\]/.test(page.fmtCtorSource || '');
  const workerNative = /\[native code\]/.test(worker.fnSource || '')
    && /^length,name$/.test(worker.fnProps || '');
  const same = !worker.error
    && worker.timeZone === page.timeZone
    && worker.offset === page.offset
    && worker.intlLocale === page.intlLocale
    && worker.language === page.language
    && worker.dateToString === page.dateToString;
  return { native, workerNative, same };
}

async function run() {
  const page = readPage();
  const worker = await readWorker();
  const v = verdictPage(page, worker);
  const tag = new URLSearchParams(location.search).get('tag') || 'load';
  const payload = { tag, page, worker, verdict: v, ua: navigator.userAgent };
  document.getElementById('out').innerHTML =
    'page   TZ  ' + page.timeZone + '  off ' + page.offset + '  loc ' + page.intlLocale + '  lang ' + page.language + '\n' +
    'worker TZ  ' + worker.timeZone + '  off ' + worker.offset + '  loc ' + worker.intlLocale + '  lang ' + worker.language + '\n' +
    'native ' + (v.native ? 'OK' : 'FAIL') + '   worker-native ' + (v.workerNative ? 'OK' : 'FAIL') +
    '   page==worker ' + (v.same ? 'OK' : 'FAIL');
  await fetch('/report', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(payload) });
  const m = /[?&]recheck=(\d+)/.exec(location.search);
  if (m) setTimeout(() => { location.href = '/recheck'; }, parseInt(m[1], 10) * 1000);
  return payload;
}

run();
</script>
</body></html>"""

# Второй замер через N секунд (второй navigation + свежий воркер)
RECHECK = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>recheck</title></head>
<body><pre id="out">recheck…</pre>
<script>
const SRC = `self.onmessage=function(){var f=Date.prototype.getTimezoneOffset;self.postMessage({
 timeZone:Intl.DateTimeFormat().resolvedOptions().timeZone,
 offset:new Date().getTimezoneOffset(),
 intlLocale:Intl.DateTimeFormat().resolvedOptions().locale,
 language:navigator.language,
 languages:(navigator.languages||[]).join(','),
 fnSource:Function.prototype.toString.call(f),
 fnProps:Object.getOwnPropertyNames(f).join(','),
 dateToString:new Date(1750000000000).toString()});};`;
function readPage(){var f=Date.prototype.getTimezoneOffset;return{
 timeZone:Intl.DateTimeFormat().resolvedOptions().timeZone,
 offset:new Date().getTimezoneOffset(),
 intlLocale:Intl.DateTimeFormat().resolvedOptions().locale,
 language:navigator.language,
 languages:(navigator.languages||[]).join(','),
 fnSource:Function.prototype.toString.call(f),
 fnProps:Object.getOwnPropertyNames(f).join(','),
 dateToString:new Date(1750000000000).toString()};}
(async function(){
const page=readPage();
const worker=await new Promise(res=>{var w;
 try{w=new Worker(URL.createObjectURL(new Blob([SRC],{type:'text/javascript'})));}catch(e){return res({error:String(e)});}
 var t=setTimeout(()=>res({error:'timeout'}),5000);
 w.onmessage=e=>{clearTimeout(t);res(e.data);};w.onerror=()=>{clearTimeout(t);res({error:'worker error'});};w.postMessage(1);});
const same=!worker.error&&worker.timeZone===page.timeZone&&worker.offset===page.offset&&worker.dateToString===page.dateToString;
const native=/\[native code\]/.test(page.fnSource||'')&&/^length,name$/.test(page.fnProps||'');
document.getElementById('out').textContent='recheck: '+page.timeZone+' / '+page.offset+' / '+page.language+'  same='+same+' native='+native;
await fetch('/report',{method:'POST',headers:{'content-type':'application/json'},
 body:JSON.stringify({tag:'recheck',page,worker,verdict:{same,native,workerNative:/\[native code\]/.test(worker.fnSource||'')}})});
})();
</script></body></html>"""


CSP_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>csp-stand</title></head>
<body><pre id="o">waiting…</pre>
<script nonce="n0nce">
async function run() {
  const src = "self.onmessage=function(){var f=Date.prototype.getTimezoneOffset;postMessage(JSON.stringify({"
    + "tz:Intl.DateTimeFormat().resolvedOptions().timeZone,"
    + "off:new Date().getTimezoneOffset(),"
    + "lang:navigator.language,"
    + "langs:(navigator.languages||[]).join(','),"
    + "src:Function.prototype.toString.call(f)}));};";
  const url = URL.createObjectURL(new Blob([src], { type: 'text/javascript' }));
  let out;
  try {
    const w = new Worker(url);
    out = await new Promise((res) => {
      const t = setTimeout(() => res('{"error":"timeout"}'), 5000);
      w.onmessage = (e) => { clearTimeout(t); res(e.data); };
      w.onerror = (e) => { clearTimeout(t); res('{"error":"worker error"}'); };
      w.postMessage(1);
    });
    w.terminate();
  } catch (e) {
    out = JSON.stringify({ error: 'construct: ' + String(e) });
  }
  window.__result = out;
  document.getElementById('o').textContent = out;
  document.title = 'done';
}
window.addEventListener('load', () => setTimeout(run, 150));
</script>
</body></html>"""


def compute(payload, headers):
    page = payload.get("page") or {}
    worker = payload.get("worker") or {}
    v = payload.get("verdict") or {}
    return {
        "ts": time.time(),
        "page": page,
        "worker": worker,
        "verdict": v,
        "headers": headers,
        "checks": {
            "1_page_worker_same": bool(v.get("same")),
            "2_api_native": bool(v.get("native")),
            "2_api_native_in_worker": bool(v.get("workerNative")),
            "accept_language_header": headers.get("accept-language", ""),
        },
    }


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _log_headers(self, path):
        with open(HEADERS_LOG, "a", encoding="utf-8") as f:
            f.write(
                json.dumps(
                    {
                        "t": time.time(),
                        "path": path,
                        "accept-language": self.headers.get("accept-language"),
                        "ua": self.headers.get("user-agent"),
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )

    def _send(self, code, body, ctype="text/html; charset=utf-8"):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("content-type", ctype)
        self.send_header("content-length", str(len(data)))
        self.send_header("cache-control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._log_headers(self.path)
        if self.path.startswith("/health"):
            return self._send(200, "ok", "text/plain")
        if self.path.startswith("/recheck"):
            return self._send(200, RECHECK)
        if self.path.startswith("/csp"):
            data = CSP_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("content-type", "text/html; charset=utf-8")
            self.send_header("content-length", str(len(data)))
            self.send_header("cache-control", "no-store")
            self.send_header(
                "content-security-policy",
                "script-src 'nonce-n0nce' 'unsafe-eval' https://challenges.cloudflare.com; worker-src blob:",
            )
            self.end_headers()
            self.wfile.write(data)
            return
        if self.path.startswith("/test") or self.path == "/":
            return self._send(200, PAGE)
        return self._send(404, "no")

    def do_POST(self):
        n = int(self.headers.get("content-length") or 0)
        raw = self.rfile.read(n) if n else b"{}"
        self._log_headers(self.path)
        try:
            payload = json.loads(raw or b"{}")
        except Exception as e:
            payload = {"error": f"bad json: {e}"}
        headers = {k.lower(): v for k, v in self.headers.items()}
        result = compute(payload, headers)
        tag = payload.get("tag") or "load"
        if tag == "load":
            out = REPORT
        elif tag == "recheck":
            out = REPORT2
        else:
            out = os.path.join(HERE, f"report-{tag}.json")
        with open(out, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(f"[stand] report {tag} -> {os.path.basename(out)}", flush=True)
        self._send(200, json.dumps({"ok": True}), "application/json")


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    for p in (REPORT, REPORT2, HEADERS_LOG):
        if os.path.exists(p):
            os.remove(p)
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    print(f"[stand] http://127.0.0.1:{port}/test", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
