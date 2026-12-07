#!/usr/bin/env python3
"""Diagnóstico do TikTok no CI (o contêiner de desenvolvimento não acessa o TikTok).

Roda o yt-dlp com os mesmos argumentos do MOVA (análise e download) em vídeos
públicos conhecidos (os testes do próprio extrator do yt-dlp), em links curtos
e em uma publicação de fotos, e imprime uma linha por link.

Uso: tiktok_diag.py <comando do yt-dlp...>
  ex.: tiktok_diag.py python -m yt_dlp
       tiktok_diag.py ./yt-dlp_linux
"""
import json
import os
import subprocess
import sys
import tempfile

URLS = [
    ("vídeo", "https://www.tiktok.com/@patroxofficial/video/6742501081818877190"),
    ("vídeo", "https://www.tiktok.com/@barudakhb_/video/6984138651336838402"),
    ("vídeo", "https://www.tiktok.com/@pokemonlife22/video/7059698374567611694"),
    ("vídeo", "https://www.tiktok.com/@moxypatch/video/7206382937372134662"),
    ("link curto /t/", "https://www.tiktok.com/t/ZTRC5xgJp"),
    ("link curto vm.", "https://vm.tiktok.com/ZTR45GpSF/"),
    ("fotos (link /video/)", "https://www.tiktok.com/@hara_yoimiya/video/7253412088251534594"),
    ("fotos (link /photo/)", "https://www.tiktok.com/@hara_yoimiya/photo/7253412088251534594"),
]

# Mesmos argumentos de core/.../extractor/YtDlp.kt (analyzeArgs / downloadArgs).
ANALYZE = ["--dump-single-json", "--flat-playlist", "--no-warnings",
           "--playlist-end", "200", "--no-playlist"]
DOWNLOAD = ["--no-warnings", "--no-mtime", "--continue", "--retries", "5",
            "--fragment-retries", "10", "--concurrent-fragments", "4", "--no-playlist",
            "-f", "bv*+ba/b", "-S", "res:1080,vcodec:h264,acodec:aac,ext:mp4:m4a",
            "--merge-output-format", "mp4"]


def run(cmd, timeout=120):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return -1, "", "TIMEOUT"


def last_error(stderr):
    lines = [l for l in stderr.splitlines() if l.strip()]
    errors = [l for l in lines if "ERROR" in l]
    return (errors or lines or ["(sem mensagem)"])[-1][:300]


def main():
    ytdlp = sys.argv[1:]
    code, out, err = run(ytdlp + ["--version"])
    print(f"yt-dlp {out.strip() or err.strip()}")
    code, out, err = run(ytdlp + ["--list-impersonate-targets"])
    available = [l for l in out.splitlines() if l.strip() and "unavailable" not in l.lower()]
    print(f"Imitação de navegador: {'sim' if len(available) > 2 else 'NÃO'}")
    print("-" * 70)

    first_ok = None
    for label, url in URLS:
        code, out, err = run(ytdlp + ANALYZE + [url])
        if code == 0 and out.strip():
            info = json.loads(out)
            formats = info.get("formats") or []
            video = [f for f in formats if (f.get("vcodec") or "none") != "none"]
            print(f"OK    {label:22} {len(formats)} formatos ({len(video)} com vídeo) · "
                  f"{(info.get('title') or '')[:40]!r}")
            if first_ok is None and video:
                first_ok = url
        else:
            print(f"FALHA {label:22} {last_error(err)}")

    print("-" * 70)
    target = first_ok or URLS[0][1]
    # Detalhes da primeira análise (imitação usada, desafio da página).
    code, out, err = run(ytdlp + ["-v", "--simulate", "--no-playlist", target])
    for line in err.splitlines():
        if any(k in line for k in ("Impersonat", "impersonat", "challenge", "ERROR", "WARNING", "Downloading webpage")):
            print("  " + line[:200])

    with tempfile.TemporaryDirectory() as tmp:
        code, out, err = run(ytdlp + DOWNLOAD + ["-o", os.path.join(tmp, "%(id)s.%(ext)s"), target], timeout=300)
        files = [os.path.join(tmp, f) for f in os.listdir(tmp)]
        done = [f for f in files if not f.endswith((".part", ".ytdl"))]
        if code == 0 and done:
            print(f"DOWNLOAD OK: {os.path.basename(done[0])} ({os.path.getsize(done[0]) // 1024} KB)")
        else:
            print(f"DOWNLOAD FALHOU: {last_error(err)}")


if __name__ == "__main__":
    main()
