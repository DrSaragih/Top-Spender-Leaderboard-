# Deployment Vercel + Firebase

Project ID Firebase: **joy-factory-top-spender**. Repository: **DrSaragih/Top-Spender-Leaderboard-**, branch **main**. Aplikasi baru benar-benar online setelah deployment dan pemeriksaan URL publik berhasil; file konfigurasi saja belum menerbitkan website.

## 1. Siapkan Firestore dan kredensial server

1. Firebase Console → pilih `joy-factory-top-spender` → Build → Firestore Database → Create database. Pilih **Standard edition**, database **(default)**, **Production mode**, lokasi Jakarta/Singapore. Catat lokasi; lokasi database tidak dapat diganti setelah dibuat.
2. Project settings → Service accounts → Firebase Admin SDK → **Generate new private key**. Simpan JSON di laptop; jangan kirim ke chat, commit GitHub, atau masukkan ke JavaScript frontend.
3. Firestore → Rules: gunakan isi `firestore.rules` dari repo (semua akses langsung browser ditolak), lalu Publish. API Vercel mengakses database lewat kredensial server, bukan lewat aturan browser terbuka.

## 2. Isi konfigurasi project Vercel

Pada layar New Project yang sudah terbuka:

| Pengaturan | Nilai |
| --- | --- |
| Repository / Branch | DrSaragih/Top-Spender-Leaderboard- / main |
| Project name | joy-factory-top-spender |
| Root Directory | ./ |
| Application / Framework Preset | **Other**; routing/function Python ditentukan `vercel.json` |
| Build Command | `python tools/build_vercel.py` (sudah di `vercel.json`) |
| Output Directory | `public` (sudah di `vercel.json`) |
| Install Command | Biarkan default |

Tambahkan Environment Variables untuk **Production**:

| Name | Value |
| --- | --- |
| FIREBASE_PROJECT_ID | `joy-factory-top-spender` |
| FIREBASE_EVENT_ID | `midnight-sale-2026-12-12` |
| FIREBASE_SERVICE_ACCOUNT_JSON | **Seluruh isi** JSON private key hasil unduhan Firebase; satu nilai, termasuk kurung `{}` |
| ADMIN_PASSWORD | Password admin pilihan Anda, minimal 12 karakter |
| ADMIN_SESSION_SECRET | Nilai acak panjang, minimal 32 karakter; buat dengan perintah di bawah |
| COOKIE_SECURE | `1` |

Buat session secret di CMD laptop:

```cmd
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Jangan gunakan contoh password/secret dari dokumentasi. Di Vercel tandai credential dan secret sebagai Sensitive bila opsi tersedia. Jangan aktifkan `FIRESTORE_EMULATOR_HOST` di Vercel. Namespace acara tidak berubah saat jadwal diubah; mengganti `FIREBASE_EVENT_ID` berarti memakai kumpulan data acara berbeda.

**Preview**: jangan menggunakan namespace dan kredensial produksi untuk deployment percobaan. Gunakan project Firebase terpisah, atau namespace berbeda dengan akses service account khusus pengujian. Jika env preview tidak diisi, API gagal tertutup (503), bukan menyimpan ke SQLite sementara.

## 3. Deploy dan aktifkan QR

1. Klik **Deploy** setelah commit konfigurasi terbaru tersedia pada main.
2. Buka URL HTTPS yang benar-benar diberikan Vercel. Nama project tidak menjamin hostname tertentu masih tersedia.
3. Project Vercel → Settings → Environment Variables → tambah **PUBLIC_URL** dengan URL tersebut, misalnya `https://alamat-yang-diberikan.vercel.app` tanpa `/admin`.
4. **Redeploy** supaya PUBLIC_URL dan variabel baru aktif. Admin → Unduh data & QR menampilkan QR publik. Domain khusus dapat ditambahkan kemudian dan PUBLIC_URL diperbarui lalu redeploy.
5. Untuk akses QR umum, pastikan **production deployment** dapat dibuka tanpa login Vercel. Periksa Settings → Deployment Protection jika HP pelanggan mendapat layar login Vercel; autentikasi admin aplikasi tetap memakai password sendiri.

## 4. Verifikasi sebelum acara

- Buka `/healthz`: harus mengembalikan `ok: true`, `storage: firestore`.
- Buka `/admin`, login, lalu atur satu jadwal acara dengan waktu WIB yang benar.
- Dari HP dengan **data seluler**, buka URL `/`. Dari videotron dengan Wi-Fi lain, buka URL `/?display=screen`.
- Lakukan pengujian pada project/namespace pengujian. Input 1–3 struk, cocokkan poin, struk ganda, antrean Typhoon, pembatalan dan CSV. Semua layar harus mengikuti perubahan sekitar 3–5 detik (poll 3 detik dan cache publik maksimal 2 detik).
- Reload admin untuk memeriksa sesi. Redeploy untuk memeriksa data tetap ada. Jangan mengisi data dummy di namespace produksi; endpoint simulasi/dummy tidak tersedia online.

Firestore menyimpan setiap transaksi, identitas struk, member, batch, tiket dan audit sebagai dokumen permanen. Penulisan memakai transaksi Firestore dengan retry; dua petugas tetap berbagi kunci struk dan kuota yang sama. SQLite hanya dipakai di RAM untuk menghitung aturan yang sama dengan versi lokal, tanpa menyimpan file di Vercel. Leaderboard publik membaca ringkasan Top 15 yang diperbarui atomik; data transaksi tidak dikirim kepada pengunjung publik.

Sesi admin memakai cookie bertanda tangan dengan HttpOnly, Secure, SameSite=Strict dan batas 12 jam, konsisten lintas instance. Logout menghapus cookie perangkat; mengganti ADMIN_SESSION_SECRET atau ADMIN_PASSWORD mencabut seluruh sesi. Batas percobaan login disimpan di Firestore. Ringkasan antrean menampilkan maksimal 130 tiket; seluruh tiket tetap ada di CSV. Pilihan struk per sesi menampilkan 100 terbesar jika member memiliki sangat banyak struk; perhitungan kelayakan/poin tetap memakai arsip lengkap.

## 5. Memindahkan transaksi dari laptop

CSV tetap berguna untuk laporan; jangan menganggap upload CSV sebagai migrasi tiket/kuota. Gunakan utilitas migrasi untuk mempertahankan ID struk, batch, pembatalan, dan konsumsi Typhoon.

Hentikan input acara saat memindahkan data dan backup database lokal. Pada folder repository yang sudah diperbarui:

```cmd
python -m pip install -r requirements.txt
python tools/migrate_firestore.py --database .data\leaderboard.sqlite3
```

Tanpa `--apply`, perintah hanya memvalidasi salinan di RAM dan menampilkan jumlah data; database sumber dibuka read-only. Jika ada nomor aktif ganda, selesaikan pembatalannya di admin lokal dahulu.

Untuk melakukan migrasi, set environment variable Firebase pada CMD dari kredensial yang disimpan lokal (jangan commit file key):

```cmd
set FIREBASE_PROJECT_ID=joy-factory-top-spender
set FIREBASE_EVENT_ID=midnight-sale-2026-12-12
```

Gunakan PowerShell untuk memuat JSON sebagai satu nilai pada sesi terminal dan menjalankan migrasi:

```powershell
$env:FIREBASE_PROJECT_ID = 'joy-factory-top-spender'
$env:FIREBASE_EVENT_ID = 'midnight-sale-2026-12-12'
$env:FIREBASE_SERVICE_ACCOUNT_JSON = Get-Content -Raw 'C:\lokasi-private\service-account.json'
python tools/migrate_firestore.py --database .data\leaderboard.sqlite3 --apply
```

Target harus **kosong**. Utilitas menolak menimpa namespace yang sudah berisi data; jangan melakukan input online sebelum migrasi. Selama penyalinan, target ditandai loading dan API menahan akses. Bila migrasi terputus, sumber lokal tetap utuh; target loading belum boleh dipakai. Pilih namespace target baru yang kosong dan samakan FIREBASE_EVENT_ID Vercel sebelum mencoba lagi, atau periksa target bersama pengelola Firebase. Setelah berhasil, gunakan **admin online** sebagai satu-satunya sumber input. Versi lokal tidak otomatis tersinkron ke cloud.

## Biaya dan batas layanan

Firebase Spark dapat digunakan selama kuota gratis mencukupi; pembacaan, penulisan, storage dan trafik tetap memiliki batas. Cache ringkasan publik mengurangi pembacaan, tetapi tidak menjamin gratis untuk jumlah pengunjung berapa pun. Pantau Usage sebelum acara; jangan mengganti ke mode rules terbuka saat terjadi error kuota.

Vercel Hobby ditujukan untuk penggunaan pribadi/nonkomersial. Acara penjualan perlu paket/izin penggunaan yang sesuai ketentuan Vercel. Konfigurasi ini tidak mengaktifkan paket berbayar atau billing secara otomatis.

## Pengujian developer

```sh
python -m unittest discover -s tests -v
```

Dengan emulator Firestore resmi Google berjalan lokal:

```sh
FIRESTORE_EMULATOR_HOST=127.0.0.1:18690 .venv/bin/python -m unittest discover -s tests -p test_cloud.py -v
FIRESTORE_EMULATOR_HOST=127.0.0.1:18690 node tests/cloud_browser.cjs
```

Test memakai project ID `demo-joy-cloud` dan namespace acak, tidak memakai credential produksi. Pengujian mencakup dua instance server terpisah, batch atomik, penyimpanan setelah reload, input bersamaan, pemulihan retry, pembatalan, promosi peringkat 16, ekspor, serta kuota Typhoon.
