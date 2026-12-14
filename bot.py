#!/usr/bin/env python3
"""ZYNORA Image — SDXS-512 Telegram bot for Railway (1 GB RAM).
Stdlib only. On first start downloads sd-cli + SDXS-512 GGUF Q8 (~683 MB).
Env vars: BOT_TOKEN, OWNER_ID
Command: /image <English prompt>
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
import urllib.error
import zipfile

BASE = os.path.dirname(os.path.abspath(__file__))
SD_DIR = os.path.join(BASE, "sd")
SD_CLI = os.path.join(SD_DIR, "sd-cli")
MODEL = os.path.join(BASE, "sdxs.gguf")
SD_ZIP_URL = ("https://github.com/leejet/stable-diffusion.cpp/releases/"
              "download/master-913-b167b94/sd-master-b167b94-bin-Linux-Ubuntu-24.04-x86_64.zip")
MODEL_URL = ("https://huggingface.co/concedo/sdxs-512-tinySDdistilled-GGUF/"
             "resolve/main/sdxs-512-tinySDdistilled_Q8_0.gguf")
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
OWNER_ID = int(os.environ.get("OWNER_ID", "0") or 0)
API = "https://api.telegram.org/bot" + BOT_TOKEN


def log(*a):
    print("[sdxs]", *a, flush=True)


def download(url, dest):
    log("downloading", url)
    req = urllib.request.Request(url, headers={"User-Agent": "zynora-img/1.0"})
    tmp = dest + ".part"
    with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
        while True:
            chunk = r.read(1024 * 1024)
            if not chunk:
                break
            f.write(chunk)
    os.replace(tmp, dest)
    log("done", dest, os.path.getsize(dest))


def ensure_files():
    if not os.path.exists(SD_CLI):
        os.makedirs(SD_DIR, exist_ok=True)
        zpath = os.path.join(BASE, "sd.zip")
        download(SD_ZIP_URL, zpath)
        with zipfile.ZipFile(zpath) as z:
            z.extractall(SD_DIR)
        os.remove(zpath)
        for root, _, files in os.walk(SD_DIR):
            for fn in files:
                p = os.path.join(root, fn)
                os.chmod(p, 0o755)
                if fn == "sd-cli" and root != SD_DIR:
                    os.rename(p, SD_CLI)
    if not os.path.exists(MODEL) or os.path.getsize(MODEL) < 600 * 1024 * 1024:
        download(MODEL_URL, MODEL)


def tg(method, payload=None, files=None):
    url = API + "/" + method
    if files:
        boundary = "----zynora" + str(int(time.time()))
        body = b""
        for k, v in (payload or {}).items():
            body += ("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n"
                     % (boundary, k, v)).encode()
        for k, (fn, data) in files.items():
            body += ("--%s\r\nContent-Disposition: form-data; name=\"%s\"; filename=\"%s\"\r\n"
                     "Content-Type: image/png\r\n\r\n" % (boundary, k, fn)).encode()
            body += data + b"\r\n"
        body += ("--%s--\r\n" % boundary).encode()
        req = urllib.request.Request(url, data=body, method="POST")
        req.add_header("Content-Type", "multipart/form-data; boundary=" + boundary)
    else:
        req = urllib.request.Request(url, data=json.dumps(payload or {}).encode(), method="POST")
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode())


def make_image(prompt):
    out = os.path.join(BASE, "out.png")
    cmd = [SD_CLI, "-m", MODEL, "-p", prompt, "-W", "512", "-H", "512",
           "--steps", "1", "--cfg-scale", "1", "-t", "2", "--mmap", "-o", out, "-v"]
    log("generating:", prompt)
    t0 = time.time()
    env = dict(os.environ)
    env["LD_LIBRARY_PATH"] = SD_DIR + ":" + env.get("LD_LIBRARY_PATH", "")
    r = subprocess.run(cmd, timeout=600, env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if r.returncode != 0:
        log("sd-cli output:", r.stdout.decode("utf-8", "replace")[-1500:])
        raise RuntimeError("sd-cli exit %s" % r.returncode)
    log("generated in %.1fs" % (time.time() - t0))
    with open(out, "rb") as f:
        return f.read()


def main():
    if not BOT_TOKEN:
        log("BOT_TOKEN env var missing")
        sys.exit(1)
    ensure_files()
    me = tg("getMe")["result"]
    log("bot online: @" + me["username"])
    offset = 0
    while True:
        try:
            updates = tg("getUpdates", {"offset": offset, "timeout": 50})["result"]
        except Exception as e:
            log("getUpdates error", e)
            time.sleep(5)
            continue
        for u in updates:
            offset = u["update_id"] + 1
            msg = u.get("message") or {}
            text = (msg.get("text") or "").strip()
            chat_id = (msg.get("chat") or {}).get("id")
            user_id = (msg.get("from") or {}).get("id")
            if not text or not chat_id:
                continue
            if OWNER_ID and user_id != OWNER_ID:
                continue
            low = text.lower()
            prompt = None
            for pre in ("/image ", "/img ", "image:", "ছবি বানাও", "ছবি তৈরি করো"):
                if low.startswith(pre):
                    prompt = text[len(pre):].strip(" :")
                    break
            if prompt is None and low.startswith("/start"):
                tg("sendMessage", {"chat_id": chat_id,
                                   "text": "ZYNORA Image (SDXS-512)\n/image a red car on a road"})
                continue
            if not prompt:
                tg("sendMessage", {"chat_id": chat_id,
                                   "text": "ছবি বানাতে লেখো: /image a cat on grass"})
                continue
            tg("sendMessage", {"chat_id": chat_id, "text": "ছবি বানাচ্ছি… ⏳"})
            try:
                png = make_image(prompt)
                tg("sendPhoto", {"chat_id": chat_id, "caption": prompt},
                   files={"photo": ("zynora.png", png)})
            except Exception as e:
                log("image error", e)
                tg("sendMessage", {"chat_id": chat_id, "text": "ছবি বানাতে সমস্যা হলো, আবার চেষ্টা করো।"})


if __name__ == "__main__":
    main()
