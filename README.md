# Top Spender · Joy Factory Through The Night

Top Spender dan antrean Typhoon untuk 12 Desember 2026, dengan admin terpadu, penyimpanan SQLite, dan sinkronisasi publik setiap 3 detik. Tidak ada data pelanggan contoh yang dimasukkan ke database.

## Menjalankan

Membutuhkan Python 3.12+. Instal dependency QR lokal dengan `python -m pip install -r requirements.txt` (Windows) atau `python3 -m pip install -r requirements.txt`.

```sh
cd /workspace/Top-Spender-Leaderboard-
python3 -m pip install -r requirements.txt
python3 server.py
```

Masukkan kata sandi admin 12–1024 karakter pada prompt terminal (input disembunyikan). Gunakan kata sandi yang sama ketika memulai ulang jika akses admin tetap sama diperlukan. Untuk service noninteraktif, sediakan `ADMIN_PASSWORD` melalui environment/secret manager deployment, jangan menulis kata sandi ke repository atau command history.

- Leaderboard: route `/`.
- Typhoon: route `/typhoon` (juga untuk videotron).
- Admin terpadu: route `/admin`, satu halaman untuk input struk, status member, poin, dan Typhoon tanpa tab.
- Videotron: route `/?display=screen`.
- Port default `8000`, dapat diubah melalui `PORT`.
- `HOST` default `0.0.0.0`; gunakan `127.0.0.1` untuk akses lokal saja.

Semua perangkat harus membuka URL server yang sama. HTML yang dibuka langsung dari file atau hosting statis tidak dapat menyimpan dan menyinkronkan transaksi. Ini adalah aplikasi satu server, bukan sinkronisasi melalui localStorage.

## Alur admin

1. Login di `/admin` menggunakan kata sandi server.
2. Masukkan **member code sekali**. Nama terdaftar otomatis terisi dan tidak dapat ditimpa. Untuk member baru, lengkapi nama depan. Poin dan riwayat Typhoon langsung diperiksa pada panel di samping formulir.
3. Isi tenant, nomor struk asli, tanggal/waktu belanja **WIB**, kategori dan nominal satu struk, lalu klik **Simpan & validasi**. Poin dan kelayakan Typhoon diperbarui otomatis. Member code/nama tetap terisi untuk struk berikutnya; gunakan **Member berikutnya** saat berganti pelanggan. Satu input struk digunakan kedua program.
4. Leaderboard mengambil data terbaru setiap 3 detik tanpa memuat ulang halaman atau mengulang animasi saat data tidak berubah.

Nominal transaksi dan total per member dibatasi Rp999.999.999. Peringkat menampilkan 10 member dengan poin tertinggi dari struk yang memenuhi minimum dan sudah berkategori; poin sama diurutkan menurut member code. Nominal rupiah tidak menjadi penentu urutan saat poin sama. Riwayat admin menampilkan 100 transaksi terakhir dengan waktu sesuai zona perangkat. Nama depan maksimal 40 huruf (boleh apostrof/tanda hubung); member code maksimal 24 huruf/angka/tanda hubung. Sesi admin berakhir setelah 12 jam atau ketika server restart.

Permintaan simpan memakai ID transaksi unik. Jika koneksi terputus saat menyimpan, gunakan kembali data di formulir dan klik simpan lagi; server memastikan ID yang sama tidak tercatat dua kali. Data permintaan yang belum terkonfirmasi dipertahankan di tab admin melalui sessionStorage. Ini tidak menyimpan kata sandi. Jangan mengubah input transaksi yang belum terkonfirmasi sampai hasilnya diketahui.

Saat server tidak terjangkau, leaderboard mempertahankan data terakhir dan menandainya **KONEKSI TERPUTUS**; sinkronisasi dilanjutkan otomatis setelah koneksi pulih. Status LIVE menunjukkan keberhasilan pengambilan data, bukan integrasi langsung dengan POS/kasir.

## Typhoon dan admin terpadu

Satu input struk digunakan untuk Top Spender dan pemeriksaan Typhoon. Top Spender tetap memakai minimum Rp500.000 **per struk**; F&B/Fashion Rp50.000 per poin, Jewel/Elektronik/Luxury Rp500.000 per poin. Menerbitkan tiket Typhoon tidak menambah atau mengurangi poin tersebut.

1. Saat server dijalankan, aturan awal mengikuti keputusan penyelenggara: **12 Desember 2026, struk malam wajib belanja mulai 22.00 WIB, struk di bawah Rp500.000 boleh untuk Typhoon, dan member pertama datang setelah 22.00 hanya mendapat satu kesempatan malam**. Lihat di **Admin → Pengaturan acara & batas waktu → Pengaturan acara Typhoon**. Pengaturan yang sudah tersimpan di database dipertahankan; perubahan hanya diizinkan sebelum tiket pertama.
2. Simpan struk di formulir **Input pembelanjaan**. Identitas wajib berisi tenant, nomor struk asli, dan waktu belanja WIB. Nominal dan poin berasal dari transaksi yang sama.
3. Panel member langsung menampilkan **Bisa ikut Typhoon**, **Menunggu**, **Sedang bermain**, atau **Sudah bermain**, beserta riwayat per sesi dan kekurangan belanja. Syarat lengkap selalu terlihat. Sistem menyarankan **1–3 struk berbeda** yang memenuhi ketentuan, milik member yang sama, pada tanggal acara dan belum dipakai. Jika perlu, buka **Struk untuk Typhoon** untuk mengubah pilihan. Pilihan manual tidak direset oleh polling.
4. Total minimal **Rp1.500.000** mengaktifkan **Masukkan antrean Typhoon** pada panel member yang sama. Kuota dan struk dikunci atomik saat tiket dibuat, bukan saat game selesai. Kelebihan nominal pada tiket tidak menjadi saldo untuk tiket berikutnya; seluruh struk terpilih sudah terpakai.
5. Petugas menekan **Mulai bermain**, kemudian **Selesaikan permainan** langsung di panel member, atau memakai tombol pada antrean di halaman yang sama. Urutan menunggu → bermain → selesai tercatat dalam audit; tiket selesai tidak bisa diaktifkan ulang. Jika response penerbitan hilang, tombol periksa ulang memakai ID permintaan yang sama sehingga tidak membuat tiket kedua.
6. Ringkasan, poin/pemenang, total member/struk, serta antrean bermain/selesai ada pada halaman yang sama. **Unduh data & QR → Tiket Typhoon & struk** mengekspor seluruh tiket beserta struk terkait, satu baris per struk. CSV transaksi juga mencantumkan identitas struk dan ID tiket Typhoon; CSV member tetap memuat seluruh poin.

Sesi pertama berlaku pada tanggal acara sebelum **22.00 WIB**. Sesi malam berlaku mulai tepat **22.00 sampai sebelum 00.00 WIB hari berikutnya**. Jam server menentukan sesi, bukan jam laptop petugas. Setiap member maksimal satu tiket per kesempatan, di seluruh perangkat. Sesi malam selalu memerlukan struk lain yang belum pernah dipakai Typhoon; struk sesi sebelumnya tidak dapat digunakan kembali. Aturan dikunci setelah tiket pertama agar kuota tidak berubah di tengah acara. Tiket yang sudah terbit masih dapat diselesaikan setelah penutupan, tetapi tiket baru ditolak.

Identitas tenant + nomor struk + tanggal belanja WIB dibuat unik, dengan normalisasi kapital/spasi. Memasukkan identitas struk sama dengan ID request baru, jam berbeda pada hari sama, atau member lain ditolak. Member code dinormalisasi ke huruf besar dan terikat nama yang sudah tercatat. Struk lama tanpa identitas tidak dianggap siap Typhoon sampai diverifikasi; verifikasi tidak menambah struk atau poin. Petugas tetap perlu mencocokkan kartu member dan struk asli: aplikasi belum tersambung ke CRM/POS, sehingga tidak memverifikasi identitas nyata atau mendeteksi nomor/tenant palsu yang sengaja diubah.

Halaman `/typhoon` menampilkan nama depan, member code, tiga peserta terdepan yang berganti otomatis saat antrean selesai, status dan jumlah peserta tanpa nominal/identitas struk. Tampilan memakai aset beruang asli, warna navy `#072768`, kaligrafi emas, salju, cahaya dan gerak maskot. Sinkron setiap tiga detik, menahan data terakhir saat offline; **M** menjeda motion, **F** fullscreen, dan `?controls=1` menampilkan tombol operator. Reduced motion dihormati. Tidak ada simulasi game, hasil hadiah acak, atau integrasi mesin Typhoon: dashboard ini mengelola kelayakan, tiket, dan antrean permainan fisik.

Uji alur browser Typhoon dengan database sementara dan jam acara deterministik:

```sh
node tests/typhoon_browser.cjs
```

## Data dan deployment

Database default: `.data/leaderboard.sqlite3` (diabaikan Git). `DATABASE_PATH` dapat menunjuk penyimpanan persisten lain. Restart proses tidak menghapus pembelanjaan. Jangan menaruh database di storage sementara untuk penggunaan acara. Backup SQLite menggunakan SQLite backup API atau hentikan server sebelum menyalin seluruh file database beserta WAL yang relevan.

Untuk akses Internet, letakkan server di belakang reverse proxy HTTPS dan tetapkan `COOKIE_SECURE=1`. Gunakan satu instance aplikasi dengan volume SQLite persisten; jangan menjalankan banyak instance dengan database terpisah. Sesi disimpan di memori dan tidak bertahan setelah restart. Route statis dibatasi sehingga source server, database, dan file tersembunyi tidak dipublikasikan. Login dibatasi 10 percobaan per alamat IP dalam 5 menit; gunakan rate limiting reverse proxy jika banyak admin berada di balik satu proxy.

Aplikasi belum di-deploy ke hosting publik. Tidak ada integrasi POS otomatis, import, pembatalan, atau penghapusan transaksi; periksa nominal sebelum menyimpan. Semua transaksi di database ini adalah untuk satu acara Midnight Sale tersebut.

## Pengujian

```sh
python3 -m pip install -r requirements.txt
python3 -m unittest discover -s tests -v
```

Menguji autentikasi, perlindungan request lintas situs, file privat, validasi, akumulasi, pengurutan, penyimpanan, dan permintaan duplikat bersamaan. Gunakan database terpisah untuk pengujian; jangan mengisi database acara dengan data demo.

## Timer pengumpulan struk

Di `/admin`, bagian **Timer pengumpulan struk**, centang **Aktifkan batas waktu**, pilih tanggal/jam berakhir dan zona WIB/WITA/WIT, lalu simpan. Timer awalnya tidak aktif; tidak ada jam penutupan yang diasumsikan. Batas waktu disimpan di SQLite dan tetap berlaku setelah restart.

Leaderboard mengambil batas dan waktu server setiap 3 detik, lalu menghitung mundur hari/jam/menit/detik secara lokal menggunakan waktu monotonik. Perbedaan pengaturan jam perangkat tidak mengubah batas server. Label batas di layar publik selalu dikonversi ke WIB. Lima menit terakhir diberi penanda mendesak. Saat nol, pengumpulan ditutup dan API menolak transaksi baru, termasuk dari tab admin lama. Pengiriman ulang ID yang sudah tersimpan tetap berhasil tanpa menambah transaksi kedua kali.

Admin dapat memperpanjang batas untuk membuka kembali atau menonaktifkan timer agar pengumpulan kembali terbuka tanpa batas waktu. Jika koneksi terputus, timer memakai batas terakhir dan menampilkan peringatan; perubahan admin baru diterima setelah koneksi pulih. Pastikan jam server benar. Memulai browser baru tanpa koneksi tidak dapat menampilkan batas yang belum pernah dimuat.

## Download data dan QR publik

Admin memiliki tombol **Unduh semua transaksi** dan **Unduh rekap per member**. Ekspor CSV mencakup semua data yang sudah tersimpan saat query dijalankan, bukan hanya 100 transaksi terakhir atau 10 besar. CSV berformat UTF-8 BOM agar nama Indonesia terbaca di Excel; angka berupa rupiah bulat tanpa pemisah ribuan. Jika Excel tidak memisahkan kolom secara otomatis, gunakan Data → From Text/CSV dan pilih delimiter koma. Waktu tersedia dalam UTC dan WIB. Nilai teks yang dapat dianggap rumus oleh spreadsheet diberi apostrof; kode numerik dengan nol di depan juga diberi apostrof untuk mempertahankan nol tersebut.

CSV adalah arsip/tabulasi, bukan backup database yang bisa langsung di-restore aplikasi. Riwayat belum memiliki fitur import. File yang selesai diunduh tidak ikut berubah saat ada transaksi baru; ekspor lagi untuk snapshot terbaru. Semua ekspor dan QR admin memerlukan login.

QR dibuat lokal pada server dengan `qrcode==8.2`; tidak mengirim URL ke layanan QR pihak ketiga. Server memakai `PUBLIC_URL` jika diatur, atau `RENDER_EXTERNAL_URL` yang disediakan Render. Hanya origin HTTPS tanpa path/query yang diterima. Tanpa alamat publik yang valid, admin menampilkan petunjuk hosting dan tidak membuat QR localhost. QR mengarah ke `/`, tidak mengandung kredensial admin. Saat ganti domain, unduh dan cetak ulang QR. Tautan videotron memakai `/?display=screen`.

Konfigurasi Render dan langkah aktivasi ada di [DEPLOY_RENDER.md](DEPLOY_RENDER.md). QR tidak menyediakan internet: laptop admin, HP pelanggan, dan videotron boleh memakai jaringan berbeda tetapi tetap membutuhkan koneksi internet ke URL hosting yang sama.

## Aturan poin dan minimum struk

Minimum **Rp500.000 per struk berlaku untuk semua kategori**. Setiap input adalah satu struk. Jangan menjumlahkan dua struk kecil menjadi satu transaksi agar lolos minimum.

| Kategori | Nilai belanja untuk 1 poin | Contoh 1 struk Rp500.000 |
| --- | --- | --- |
| F&B | Rp50.000 | 10 poin |
| Fashion | Rp50.000 | 10 poin |
| Elektronik | Rp500.000 | 1 poin |
| Perhiasan | Rp500.000 | 1 poin |
| Luxury | Rp500.000 | 1 poin |

Poin = `floor(nominal struk / tarif kategori)` hanya jika nominal satu struk minimal Rp500.000. Pembulatan dilakukan **per struk**, lalu poin dijumlahkan per member. Sisa rupiah tidak diakumulasikan, termasuk antar kategori bertarif sama. Dua struk Elektronik masing-masing Rp750.000 menghasilkan 1 + 1 = 2 poin; dua struk Fashion masing-masing Rp525.000 menghasilkan 10 + 10 = 20 poin.

Struk di bawah minimum tetap dicatat untuk arsip, tetapi mendapat **0 poin**. Dua struk Rp250.000 tidak menghasilkan poin walaupun totalnya Rp500.000. Member yang belum mempunyai struk memenuhi minimum tidak muncul pada leaderboard. Admin melihat estimasi poin sebelum menyimpan dan total poin member dari server setelah tersimpan. Riwayat serta CSV transaksi mencantumkan kategori, tarif, poin per struk, dan status kelayakan. CSV rekap mencantumkan total poin, nominal rupiah, serta jumlah struk memenuhi minimum/belum berkategori.

### Update database lama

Backup database terlebih dahulu, hentikan proses, jalankan `git pull origin main`, instal dependency dengan `python -m pip install -r requirements.txt`, lalu mulai lagi `python server.py`. Startup menambah kategori, identitas struk, dan tabel tiket Typhoon tanpa menghapus atau menebak transaksi lama. Struk lama tetap menghasilkan poin sesuai kategori; agar bisa dipakai Typhoon, cocokkan identitasnya melalui **panel status member → Verifikasi struk lama**. Muat ulang tab admin dan semua layar leaderboard setelah update.

Bagian **Periksa transaksi lama** pada halaman admin menampilkan 100 struk belum berkategori per batch. Cocokkan nama, member code, nominal, dan waktu dengan struk asli, lalu pilih kategori. Batch berikutnya muncul otomatis. Penetapan kategori tetap dapat dilakukan setelah timer ditutup karena hanya memperbarui metadata transaksi yang sudah tercatat. Kategori yang sudah ditetapkan tidak bisa diganti melalui UI ini. Struk di bawah minimum tetap 0 poin. Transaksi belum berkategori tidak dihitung menjadi poin dan ditandai dalam ekspor; selesaikan pemeriksaan sebelum acara.

Versi ini tetap menggunakan Python/SQLite. Migrasi Vercel/Firebase belum dilakukan.

### Pilihan Jewel / Non-jewel

Form admin mewajibkan pilihan **Jewel / Perhiasan** atau **Non-jewel**. Jewel langsung memakai kategori Perhiasan (Rp500.000 per poin) tanpa memilih subkategori. Non-jewel membutuhkan pilihan F&B, Fashion, Elektronik, atau Luxury: Elektronik/Luxury tetap Rp500.000 per poin; F&B/Fashion Rp50.000 per poin. Mengubah jenis belanja langsung memperbarui pratinjau. Riwayat menampilkan jenis dan kategori.

CSV transaksi mencantumkan **Jenis Belanja** (`Jewel`, `Non-jewel`, atau `Belum dikategorikan` untuk data lama), **Kategori**, tarif, dan poin struk. CSV rekap mencantumkan jumlah struk dan poin Jewel/Non-jewel secara terpisah. Jenis diturunkan dari kategori yang tersimpan di server sehingga tidak ada flag terpisah yang bisa bertentangan dengan perhitungan poin.

## Tampilan poin dan pembaruan halaman

Podium dan tabel publik menampilkan poin (contoh `10 poin`), tanpa memformat skor sebagai rupiah. Jika API mengirim poin kosong/tidak valid, tampilan mempertahankan data valid terakhir dan menampilkan **DATA POIN BELUM SESUAI**; nominal rupiah tidak pernah ditebak menjadi poin. Format tampilan tidak menghasilkan `RpNaN` atau menyamarkan data invalid sebagai 0 poin.

Server memberi HTML dan API penanda versi yang sama, menambahkan versi pada URL script, dan menonaktifkan cache file statis. Tab yang sudah memakai mekanisme versi ini akan memuat ulang otomatis bila server menjalankan versi tampilan baru, dengan mode videotron dan jeda animasi dipertahankan. Setelah update dari versi lama yang masih menampilkan `RpNaN`, tetap perlu hentikan server, `git pull origin main`, jalankan `python server.py`, lalu **Ctrl+F5 sekali** di semua layar. Tab versi lama belum memiliki mekanisme pembaruan tersebut.

Tema **Joy Factory Through The Night** memakai latar navy malam, kartu pemenang ivory/emas, dan angka poin besar. Halaman publik hanya menampilkan informasi leaderboard, indikator koneksi, serta timer ringkas jika diaktifkan. Hero promosi, ticker, tanggal dekoratif dan teks footer sudah dihilangkan. Dekorasi pabrik mainan berada di bawah panel data. Satu peserta ditempatkan di tengah; layout menyesuaikan dua/tiga peserta dan daftar peringkat berikutnya. Pesan tambahan hanya muncul saat data/koneksi bermasalah atau pengumpulan ditutup.

Aset aktif memakai enam pose beruang asli dari Bear.zip kiriman pengguna, rumah pabrik baru di kiri bawah, serta ornamen bola SVG awal yang kini bercahaya. Podium, pendamping judul, dan dekorasi bawah menggunakan pose beruang yang berbeda; mahkota, bintang, dan detail arsitektur memakai SVG orisinal. Semua aset dilayani oleh server aplikasi. Dekorasi dan salju berada di belakang panel data yang solid.

Tekan **M** untuk jeda/putar animasi, **R** untuk mengulang sequence pembuka, **F** untuk fullscreen pada browser yang mendukung. Untuk menampilkan tombol operator, tambahkan `?controls=1` atau `?display=screen&controls=1`. Secara default tombol tersembunyi dari layar pelanggan. Jeda animasi tidak menghentikan sinkronisasi poin. Pengaturan reduced motion perangkat tetap didukung.

Admin memakai satu halaman: formulir pembelanjaan dan status member berdampingan di desktop, tersusun vertikal di HP. Pilihan Jewel/Non-jewel, pratinjau poin, seluruh syarat program, antrean dan peringkat tetap tersedia. Riwayat, pengaturan acara/timer, verifikasi data lama dan unduhan dapat dibuka tanpa berpindah halaman. Status member disinkronkan setiap tiga detik, termasuk bila petugas lain memulai atau menyelesaikan permainan. Pergantian kode langsung menonaktifkan tindakan member sebelumnya; response lookup yang terlambat tidak boleh mengganti customer yang sedang dipilih.

## Pengujian browser opsional

Runtime produksi hanya memerlukan Python dan `requirements.txt`. Untuk pengujian UI saja, gunakan Node.js dan Playwright:

```sh
npm install --no-save --package-lock=false playwright
npx playwright install chromium
node tests/browser_smoke.cjs
```

Runner memakai database sementara dan kata sandi acak, lalu membersihkannya; database acara tidak diisi data demo. Memeriksa input Jewel/Non-jewel, peringkat live, admin satu halaman, timer, kedua CSV, QR, keyboard, validasi poin, pergantian versi, pemulihan koneksi, serta enam viewport hingga 4K. Chromium sistem `/usr/bin/chromium` digunakan bila tersedia; `BROWSER_EXECUTABLE` dan `PYTHON_BIN` bisa dipakai untuk memilih executable. Pada Windows tanpa virtualenv, tetapkan `PYTHON_BIN=python` sebelum menjalankan runner. Screenshot pengujian disimpan di direktori sementara sistem.

## Mode festival Joy Factory

Dekorasi pabrik malam kini lebih meriah: garland lampu merah/emas/mint di atas, mahkota emas di peringkat pertama, bintang kecil di latar, dan ilustrasi 3D pabrik mainan di bawah. Area nama, member code dan poin menggunakan panel solid agar hiasan tidak menutupi data. Tampilan tetap tanpa teks promosi; timer ringkas dipertahankan.

Perayaan partikel berlangsung singkat saat poin bertambah, peserta baru masuk peringkat, atau pemimpin berubah setelah data awal dimuat. Refresh dengan data identik tidak mengulang efek. Pembukaan halaman pertama tidak membuat perayaan palsu. Jumlah partikel dibatasi 16 untuk kenaikan poin dan 28 untuk pergantian pemimpin, lalu dibersihkan otomatis; tidak ada loop partikel terus-menerus. Efek dilewati saat tab tidak terlihat, animasi dijeda (**M**), atau perangkat memilih reduced motion. Poin dan timer tetap tersinkron ketika animasi dijeda. Tidak ada suara.

Aset runtime dilayani langsung oleh server sendiri. Tidak ada ketergantungan layanan Higgsfield/Figma atau layanan gambar pihak ketiga pada saat aplikasi dipakai. SVG mahkota/bintang dapat diimpor ke editor vektor seperti Figma. Detail aset ada di [assets/README.md](assets/README.md).

### Sequence dan bagian aset bergerak

Pembuka menampilkan podium secara berurutan, diikuti mahkota dan baris peringkat selama 2,4 detik. Kenaikan poin memberi gerak singkat pada angka terbaru selama 1,4 detik. Pergantian juara memicu penobatan mahkota, sorot cahaya, halo emas, dan lambaian maskot selama 3,4 detik. Sequence juara diprioritaskan bila pembaruan poin lain datang; angka dan peringkat terbaru tetap langsung tampil. Tidak ada angka poin simulasi atau penghitungan dari nol.

Pose beruang melambai, melompat dan menari bergerak lembut sebagai satu kesatuan; trio ornamen berayun dan maskot membungkuk singkat saat juara berubah. Kereta yang melintas, robot vektor dan bola salju vektor sudah dihapus. `motion.js` mengunduh setiap PNG sekali per halaman lalu memakai object URL yang sama untuk podium dan figur samping; perubahan poin tidak mengunduh ulang gambar. Pemuatan gagal memakai placeholder dekoratif dan dicoba lagi dengan jeda bertahap, serta saat koneksi pulih. Tidak ada dependency runtime baru.

Pintasan **R**/tombol **Putar sequence** hanya mengulang pembuka. Jeda **M**, perpindahan tab ke latar, atau perubahan ke reduced motion membatalkan sequence dan membersihkan partikel. Motion latar dijeda saat tab tersembunyi. Pembaruan identik tidak memulai sequence ulang. Semua angka tetap terlihat sejak data diterima, termasuk saat pembuka berjalan.

### Christmas Bear & Toy Factory

Komposisi memakai enam beruang asli Bear.zip: pose melambai, melompat dan menari pada podium; pose santai di samping judul serta layar kosong; pose candy cane di tengah bawah; dan pose hadiah di kanan bawah. Rumah pabrik baru menempati sisi kiri. Bola atas memakai aset SVG awal dengan warna ruby/navy/ivory serta cahaya dan kilau. Trio ornamen PNG kiriman tetap disimpan sebagai arsip. Dekorasi dibatasi tingginya agar tidak tertutup peringkat. Pada tablet, beruang tengah disembunyikan; pada HP, kedua figur bawah disembunyikan agar rumah dapat tampil lebih besar dan utuh.

Latar menggabungkan aurora navy/emas, bokeh bergerak, pita cahaya lengkung, gugusan lampu berbentuk pohon, sorot panggung, salju dan jejak cahaya. Diagram pohon besar digantikan oleh titik cahaya, sedangkan garis pabrik dan roda gigi diperhalus. Kolam elemen tetap berisi 24 bokeh, 84 titik pohon dan 36 salju; detail dikurangi pada HP. Tidak ada loop JavaScript per frame.

Reduced motion menghentikan semua animasi dan menyembunyikan salju, bokeh, jejak cahaya serta kilau. M menjeda latar dan figur sementara poin/timer tetap diperbarui. SVG yang digandakan mendapat ID gradient/clip unik. Semua aset dan stylesheet ikut penanda versi otomatis agar layar memuat versi terbaru setelah server dimulai ulang. Detail sumber, format dan penggunaan aset ada di [assets/README.md](assets/README.md).

### Judul dan warna acara

Judul publik **Top Spender** memakai kaligrafi Great Vibes yang dilayani dari `assets/fonts/GreatVibes-Regular.ttf`, dengan gradasi emas dan garis dekoratif. Font berlisensi SIL Open Font License; lisensi disertakan di `assets/fonts/GreatVibes-OFL.txt`. Berkshire Swash dan lisensinya dipertahankan sebagai cadangan. Halaman tetap dapat memakai font lokal tanpa mengambil font dari pihak ketiga saat acara berjalan. Warna navy utama adalah `#072768`, dengan panel poin solid dan aksen ivory/emas. Opacity arsitektur rumah latar dinaikkan menjadi 24% pada layar besar dan 16% pada HP.

### Paket aset Bear.zip

Ketujuh PNG kiriman disimpan tanpa perubahan piksel dan diberi nama URL sederhana di `assets/bears`; enam beruang dipakai pada halaman aktif, sementara trio ornamen PNG telah diganti kembali dengan bola SVG awal sesuai permintaan terbaru. Manifest mencatat nama asal serta SHA-256; pengujian server memverifikasi file yang disajikan sesuai manifest. Enam figur beruang hanya diunduh sekali per halaman dan dipakai kembali selama pembaruan poin, termasuk salinan maskot di layar kosong. Paket asli sekitar 14 MiB; nama, kode member dan poin tetap muncul sambil aset dimuat. Beruang tengah disembunyikan pada tablet; HP menampilkan rumah yang lebih besar tanpa figur bawah agar tidak bertumpuk. Warna utama `#072768` dan opacity arsitektur latar dipertahankan; judul kini memakai kaligrafi Great Vibes.

### Rumah kiri dan ornamen bercahaya

Rumah pabrik baru `assets/joy-left-factory.png` dibuat sebagai bangunan utuh dengan jendela amber, atap bersalju, ornamen emas, dan workshop mainan. Rumah selalu berada di kiri bawah dengan skala responsif. Ilustrasi parade tengah sebelumnya tidak lagi dimuat.

Aset `joy-bauble.svg` dipakai kembali untuk tiga bola di atas: ruby, navy, dan ivory. Halo berpendar, pantulan menyapu lacquer, dan kilau kecil berjalan bergantian. Sumber SVG diduplikasi dengan ID gradient/clip unik. Semua animasi mengikuti M, reduced motion, dan status tab. Poin serta timer tetap diperbarui saat animasi dijeda.

### Panggung dan wordmark kaligrafi

Rumah diperbesar sekitar 40–50% pada viewport utama. `presentation.css` menempatkan judul, panel peringkat, dan scenery dalam alur halaman dengan ruang masing-masing, sehingga rumah tetap utuh di kiri. Ukuran kartu, avatar, mahkota, tabel, timer dan ornamen disesuaikan bersama. Mode signage tetap muat pada 1280 × 720, 1920 × 1080 dan 4K; HP dapat menggulir daftar hingga rumah.

Wordmark Great Vibes memakai gradasi emas bergerak, garis dekoratif SVG, dan kilau. Rumah memiliki cahaya jendela berdenyut lembut, uap cerobong, serta titik cahaya yang naik. R memutar ulang pembuka yang juga menggambar garis judul dan menggerakkan rumah masuk. Pergantian juara memberi respons singkat pada cahaya rumah dan judul tanpa menunda angka poin. Tidak ada loop JavaScript per frame atau unduhan aset tambahan setiap polling.

M menjeda semua efek termasuk halo podium; reduced motion menghentikan animasi dan menyembunyikan kilau judul, uap serta titik cahaya rumah. Font dan seluruh aset dilayani oleh server sendiri.
