
import io
import os
import re
import zipfile
import requests
import time

from urllib.parse import urlparse
from flask import Flask, jsonify, render_template, request, send_file
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout

app = Flask(__name__)

MAX_IMAGES = 40

ALLOWED_HOSTS = ("shopee.co.id", "shopee.com", "shope.ee")
IMAGE_HOSTS = ("susercontent.com", "shopee.co.id")


def host_allowed(host, allowed_hosts):
    host = (host or "").lower().rstrip(".")
    return any(
        host == domain or host.endswith("." + domain)
        for domain in allowed_hosts
    )


def valid_shopee_url(value):
    try:
        p = urlparse(value.strip())
        return (
            p.scheme in ("http", "https")
            and host_allowed(p.hostname, ALLOWED_HOSTS)
            and not p.username
            and not p.password
        )
    except Exception:
        return False


def valid_image_url(value):
    try:
        p = urlparse(value)
        return (
            p.scheme == "https"
            and host_allowed(p.hostname, IMAGE_HOSTS)
        )
    except Exception:
        return False


def extract_images(product_url):
    images = []

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--no-sandbox"]
        )

        page = browser.new_page(
            viewport={"width": 1365, "height": 900},
            user_agent=(
                "Mozilla/5.0 (X11; Linux x86_64) "
                "AppleWebKit/537.36 "
                "Chrome/120 Safari/537.36"
            )
        )

        try:
            page.goto(
                product_url,
                wait_until="commit",
                timeout=60000
            )

            try:
                page.wait_for_load_state(
                    "domcontentloaded",
                    timeout=20000
                )
            except PlaywrightTimeout:
                pass

            page.wait_for_timeout(8000)

            final_url = page.url

            if not valid_shopee_url(final_url):
                raise ValueError(
                    "Link dialihkan ke luar domain Shopee."
                )

            # Baca semua sumber gambar dalam satu evaluasi.
            found = []

            for attempt in range(3):
                try:
                    found = page.evaluate("""
                    () => {
                        const result = [];

                        document.querySelectorAll("img").forEach(e => {
                            const u = e.currentSrc || e.src;
                            if (u) result.push(u);
                        });

                        const meta = document.querySelector(
                            'meta[property="og:image"]'
                        );

                        if (meta && meta.content) {
                            result.unshift(meta.content);
                        }

                        document.querySelectorAll(
                            "[style*='background-image']"
                        ).forEach(e => {
                            const bg = getComputedStyle(e).backgroundImage;
                            const match = bg.match(/url\\\\(["']?(.*?)["']?\\\\)/);
                            if (match) result.push(match[1]);
                        });

                        return result;
                    }
                    """)
                    break

                except Exception:
                    if attempt == 2:
                        raise
                    page.wait_for_timeout(3000)

            for u in found:
                if not isinstance(u, str):
                    continue

                if not valid_image_url(u):
                    continue

                if not (
                    re.search(
                        r"\.(jpg|jpeg|png|webp)(\?|$)",
                        u,
                        re.I
                    )
                    or "/file/" in u
                    or "/file-" in u
                ):
                    continue

                if u not in images:
                    images.append(u)

                if len(images) >= MAX_IMAGES:
                    break

            return (
                images,
                final_url,
                None
            )

        finally:
            browser.close()


@app.get("/")
def home():
    return render_template("index.html")


@app.post("/api/extract")
def api_extract():
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()

    if not valid_shopee_url(url):
        return jsonify(
            error="Masukkan link produk Shopee yang valid."
        ), 400

    try:
        images, final_url, status = extract_images(url)

        if not images:
            return jsonify(
                error=(
                    "Foto belum ditemukan. Shopee mungkin "
                    "membatasi akses otomatis atau meminta verifikasi."
                ),
                final_url=final_url,
                http_status=status,
                images=[]
            )

        return jsonify(
            images=images,
            final_url=final_url,
            count=len(images)
        )

    except PlaywrightTimeout:
        return jsonify(
            error="Waktu tunggu habis. Silakan coba lagi."
        ), 504

    except Exception as e:
        app.logger.exception("Extraction error")
        return jsonify(error=str(e)), 502


@app.post("/api/download")
def api_download():
    data = request.get_json(silent=True) or {}
    urls = data.get("images") or []

    if (
        not isinstance(urls, list)
        or not urls
        or len(urls) > MAX_IMAGES
    ):
        return jsonify(error="Daftar gambar tidak valid."), 400

    mem = io.BytesIO()
    added = 0

    with zipfile.ZipFile(
        mem,
        "w",
        zipfile.ZIP_DEFLATED
    ) as z:
        for i, u in enumerate(urls, 1):
            try:
                if not isinstance(u, str):
                    continue

                if not valid_image_url(u):
                    continue

                r = requests.get(
                    u,
                    timeout=20,
                    headers={
                        "User-Agent": "Mozilla/5.0",
                        "Referer": "https://shopee.co.id/"
                    },
                    stream=True
                )

                r.raise_for_status()

                content_type = r.headers.get(
                    "content-type", ""
                ).lower()

                if not content_type.startswith("image/"):
                    r.close()
                    continue

                content = r.content
                r.close()

                if len(content) > 15 * 1024 * 1024:
                    continue

                ext = ".jpg"

                if "png" in content_type:
                    ext = ".png"
                elif "webp" in content_type:
                    ext = ".webp"
                elif "gif" in content_type:
                    ext = ".gif"

                z.writestr(
                    f"produk_{i:02d}{ext}",
                    content
                )
                added += 1

            except Exception:
                continue

    if not added:
        return jsonify(
            error="Gambar tidak berhasil diunduh. CDN mungkin menolak permintaan."
        ), 502

    mem.seek(0)

    return send_file(
        mem,
        mimetype="application/zip",
        as_attachment=True,
        download_name="foto-produk-shopee.zip"
    )


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8000"))
    )
