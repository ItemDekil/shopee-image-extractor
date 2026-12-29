# Shopee Image Extractor

Aplikasi web sederhana untuk memasukkan link produk Shopee, menampilkan URL foto yang dapat diakses publik, dan mengunduhnya sebagai ZIP.

## Jalankan di Ubuntu VPS dengan Docker

```bash
git clone https://github.com/USERNAME/shopee-image-extractor.git
cd shopee-image-extractor
docker compose up -d --build
```

Buka `http://IP-VPS:8000` untuk uji coba. Untuk subdomain, arahkan DNS A record subdomain ke IP VPS, lalu pasang reverse proxy Nginx + HTTPS yang meneruskan trafik ke `127.0.0.1:8000`.

## Upload ke GitHub

Buat repository baru bernama `shopee-image-extractor`, lalu dari folder proyek:

```bash
git init
git add .
git commit -m "Initial Shopee image extractor"
git branch -M main
git remote add origin https://github.com/USERNAME/shopee-image-extractor.git
git push -u origin main
```

## Batasan

Shopee dapat mengubah struktur halaman, memblokir browser otomatis, menampilkan CAPTCHA, atau mensyaratkan login. Aplikasi ini tidak melewati mekanisme tersebut. Bila tidak ada gambar yang ditemukan, gunakan gambar yang dapat diakses secara sah atau unggah gambar sendiri. Jangan gunakan untuk mengambil konten yang tidak memiliki izin.
