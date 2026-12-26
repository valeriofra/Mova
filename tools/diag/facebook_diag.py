#!/usr/bin/env python3
"""Diagnóstico do Facebook no CI (o contêiner de desenvolvimento não acessa o Facebook).

Para cada link: roda o yt-dlp como no Android (sem imitação de navegador) e
abre a página num Chromium de verdade, como o navegador invisível do app,
nas versões de computador e de celular, executando o MESMO script do app
(WebPageVideo.SCRIPT, lido do código). Depois confere se o arquivo escolhido
baixa sem login (sem cookies), como o app faz.

Uso: facebook_diag.py
"""
import json
import os
import re
import subprocess
import time
import urllib.request

from playwright.sync_api import sync_playwright

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
KOTLIN = os.path.join(ROOT, "core/src/main/kotlin/io/github/valeriofra/mova/core/extractor/WebPageVideo.kt")
SCRIPT = open(KOTLIN, encoding="utf-8").read().split('val SCRIPT: String = """')[1].split('""".trimIndent()')[0]

URLS = [
    ("testador (watch)", "https://www.facebook.com/watch/?v=1108555441974058"),
    ("testador (reel)", "https://www.facebook.com/reel/1108555441974058"),
    ("CNN", "https://www.facebook.com/cnn/videos/10155529876156509/"),
    ("video.php", "https://www.facebook.com/video.php?v=274175099429670"),
    ("ESL", "https://www.facebook.com/WatchESLOne/videos/359649331226507/"),
]

MOBILE_UA = ("Mozilla/5.0 (Linux; Android 14; Pixel 8 Build/AP2A; wv) AppleWebKit/537.36 "
             "(KHTML, like Gecko) Version/4.0 Chrome/{v} Mobile Safari/537.36")
DESKTOP_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/{v} Safari/537.36")

# Mesma ordem de WebPageVideo.rank (menor é melhor).
SOURCE_RANK = {"full-hd": -20, "full-sd": -15, "video": 0, "meta": 10}
DIRECT = re.compile(r"\.(mp4|m4v|webm|mov)(\?|$)", re.I)
STREAM = re.compile(r"\.m3u8(\?|$)", re.I)


def rank(url, kind):
    fmt = 0 if DIRECT.search(url) else 1 if STREAM.search(url) else 2
    return SOURCE_RANK.get(kind, 20) + fmt


def best(urls):
    ok = [(u["url"], u["kind"]) for u in urls
          if u["kind"] != "page" or DIRECT.search(u["url"]) or STREAM.search(u["url"])]
    return min(ok, key=lambda x: rank(*x)) if ok else None


def probe(url):
    """Primeiro KB do arquivo, sem cookies, com o User-Agent do baixador do app."""
    req = urllib.request.Request(url, headers={"User-Agent": "MOVA/0.1 (Android)", "Range": "bytes=0-1023"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            total = (r.headers.get("Content-Range") or "").split("/")[-1]
            size = f"{int(total) // 1024} KB" if total.isdigit() else "?"
            return f"HTTP {r.status} {r.headers.get('Content-Type')} {size}"
    except Exception as e:  # noqa: BLE001
        return f"FALHOU {e}"


# Python de cada mecanismo: Android (yt-dlp puro) e computador (com curl_cffi, imitando o Chrome).
PY_ANDROID = os.environ.get("PY_ANDROID", "python")
PY_PC = os.environ.get("PY_PC")


def ytdlp(url, python=PY_ANDROID, extra=()):
    p = subprocess.run([python, "-m", "yt_dlp", "-J", "--no-playlist", "--no-warnings", *extra, url],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    if p.returncode == 0:
        info = json.loads(p.stdout)
        return f"OK {len(info.get('formats') or [])} formatos · {(info.get('title') or '')[:40]!r}"
    err = [l for l in p.stderr.splitlines() if "ERROR" in l] or p.stderr.splitlines() or ["?"]
    return "FALHA " + err[-1][:160]


def scan(browser, ua, url, mobile):
    ctx = browser.new_context(user_agent=ua, locale="pt-BR", is_mobile=mobile,
                              viewport={"width": 412, "height": 915} if mobile else {"width": 1366, "height": 768})
    page = ctx.new_page()
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        found = None
        for _ in range(8):  # como o app: até 8 buscas, a cada 1,2 s
            time.sleep(1.2)
            out = json.loads(page.evaluate(SCRIPT))
            found = best(out["urls"])
            if found and found[1] != "page":
                break
        kinds = {}
        for u in out["urls"]:
            kinds[u["kind"]] = kinds.get(u["kind"], 0) + 1
        login = "/login" in page.url or page.locator("input[name=pass]").count() > 0
        head = f"página {page.url[:70]} · login na tela: {'sim' if login else 'não'} · achados {kinds}"
        if not found:
            return head, "NADA ENCONTRADO"
        return head, f"{found[1]} → {probe(found[0])}"
    except Exception as e:  # noqa: BLE001
        return f"erro ao abrir: {e}"[:200], "NADA ENCONTRADO"
    finally:
        ctx.close()


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        version = browser.version
        print(f"Chromium {version}")
        for label, url in URLS:
            print("=" * 72)
            print(f"{label}: {url}")
            print(f"  yt-dlp (Android): {ytdlp(url)}")
            if PY_PC:
                print(f"  yt-dlp (computador, imitando Chrome): {ytdlp(url, PY_PC, ('--impersonate', 'chrome'))}")
            for name, ua, mobile in (("computador", DESKTOP_UA.format(v=version), False),
                                     ("celular", MOBILE_UA.format(v=version), True)):
                head, result = scan(browser, ua, url, mobile)
                print(f"  página ({name}): {result}")
                print(f"      {head}")
        browser.close()


if __name__ == "__main__":
    main()
