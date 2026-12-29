import io, os, re, zipfile
from urllib.parse import urlparse
from flask import Flask, jsonify, render_template, request, send_file
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout

app = Flask(__name__)
MAX_IMAGES = 40
ALLOWED_HOSTS = ("shopee.co.id", "shopee.com", "shope.ee")

def valid_shopee_url(value):
    try:
        p = urlparse(value.strip())
        return p.scheme in ("http", "https") and any((p.hostname or "").lower() == h or (p.hostname or "").lower().endswith("." + h) for h in ALLOWED_HOSTS)
    except Exception:
        return False

def extract_images(product_url):
    images = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 1365, "height": 900}, user_agent="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36")
        try:
            response = page.goto(product_url, wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(5000)
            # Redirect destination is checked to prevent the short URL opening an unrelated host.
            final_url = page.url
            if not valid_shopee_url(final_url):
                raise ValueError("Link dialihkan ke alamat di luar domain Shopee.")
            found = page.eval_on_selector_all("img", "els => els.map(e => e.currentSrc || e.src).filter(Boolean)")
            meta = page.locator('meta[property="og:image"]').get_attribute("content") if page.locator('meta[property="og:image"]').count() else None
            if meta:
                found.insert(0, meta)
            for u in found:
                if not isinstance(u, str) or not u.startswith("https://"):
                    continue
                host = (urlparse(u).hostname or "").lower()
                # Product photos commonly use Shopee's image CDN. Keep only image-like CDN URLs.
                if "shopee" not in host and "shp.ee" not in host:
                    continue
                if re.search(r"\.(jpg|jpeg|png|webp)(\?|$)", u, re.I) or "file/" in u or "file-" in u:
                    if u not in images:
                        images.append(u)
            return images[:MAX_IMAGES], final_url, (response.status if response else None)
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
        return jsonify(error="Masukkan link produk Shopee yang valid."), 400
    try:
        images, final_url, status = extract_images(url)
        if not images:
            return jsonify(error="Belum menemukan foto. Shopee mungkin membatasi akses otomatis atau halaman meminta verifikasi.", final_url=final_url, http_status=status, images=[]), 200
        return jsonify(images=images, final_url=final_url, count=len(images))
    except PlaywrightTimeout:
        return jsonify(error="Waktu tunggu habis saat membuka Shopee. Coba lagi beberapa saat."), 504
    except Exception as e:
        return jsonify(error=str(e)), 502

@app.post("/api/download")
def api_download():
    data = request.get_json(silent=True) or {}
    urls = data.get("images") or []
    if not isinstance(urls, list) or not urls or len(urls) > MAX_IMAGES:
        return jsonify(error="Daftar gambar tidak valid."), 400
    import requests
    mem = io.BytesIO()
    added = 0
    with zipfile.ZipFile(mem, "w", zipfile.ZIP_DEFLATED) as z:
        for i, u in enumerate(urls, 1):
            try:
                p = urlparse(u)
                host = (p.hostname or "").lower()
                if p.scheme != "https" or ("shopee" not in host and "shp.ee" not in host):
                    continue
                r = requests.get(u, timeout=20, headers={"User-Agent": "Mozilla/5.0", "Referer": "https://shopee.co.id/"})
                r.raise_for_status()
                if not r.headers.get("content-type", "").startswith("image/"):
                    continue
                ext = ".jpg"
                ct = r.headers.get("content-type", "")
                if "png" in ct: ext = ".png"
                elif "webp" in ct: ext = ".webp"
                z.writestr(f"produk_{i:02d}{ext}", r.content)
                added += 1
            except Exception:
                continue
    if not added:
        return jsonify(error="Gambar tidak berhasil diunduh. Bisa jadi CDN menolak permintaan."), 502
    mem.seek(0)
    return send_file(mem, mimetype="application/zip", as_attachment=True, download_name="foto-produk-shopee.zip")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
