> **Online di Vercel + Firebase:** konfigurasi dan panduan lengkap ada di [DEPLOY_VERCEL.md](DEPLOY_VERCEL.md). Project ID: `joy-factory-top-spender`. Instalasi lokal berikut tetap dapat digunakan, tetapi database lokal tidak otomatis tersinkron ke cloud.

# Top Spender · Joy Factory Through The Night

Top Spender dan antrean Typhoon untuk 12 Desember 2026, dengan admin terpadu, penyimpanan SQLite, dan sinkronisasi publik setiap 3 detik. Data acara dimulai tanpa pelanggan contoh; tombol 30 peserta dummy tersedia hanya di mode uji.

## Menjalankan

Membutuhkan Python 3.12+. Instal dependency QR lokal dengan `python -m pip install -r requirements.txt` (Windows) atau `python3 -m pip install -r requirements.txt`.

```sh
cd /workspace/Top-Spender-Leaderboard-
python3 -m pip install -r requirements.txt
python3 server.py
```

Masukkan kata sandi admin 12–1024 karakter pada prompt terminal (input disembunyikan). Gunakan kata sandi yang sama ketika memulai ulang jika akses admin tetap sama diperlukan. Untuk service noninteraktif, sediakan `ADMIN_PASSWORD` melalui environment/secret manager deployment, jangan menulis kata sandi ke repository atau command history.

- Leaderboard: route `/`.
- Layar publik hanya Top Spender. Route lama `/typhoon` dialihkan ke `/`; status dan antrean Typhoon dikelola di admin utama.
- Admin terpadu: route `/admin`, satu halaman untuk input struk, status member, poin, dan Typhoon tanpa tab.
- Videotron: route `/?display=screen`.
- Port default `8000`, dapat diubah melalui `PORT`.
- `HOST` default `0.0.0.0`; gunakan `127.0.0.1` untuk akses lokal saja.

Semua perangkat harus membuka URL server yang sama. HTML yang dibuka langsung dari file atau hosting statis tidak dapat menyimpan dan menyinkronkan transaksi. Ini adalah aplikasi satu server, bukan sinkronisasi melalui localStorage.

## Uji coba sebelum 12 Desember

Acara asli tetap khusus **12 Desember 2026 WIB**. Sebelum tanggal tersebut, antrean produksi memang belum dibuka. Untuk simulasi gunakan server mode uji, tanpa mengubah tanggal atau database acara asli:

```bat
python server.py --uji-coba
```

Mode uji memakai **port 18581** dan file **`.data/uji-coba.sqlite3`** yang terpisah dari database acara. Buka `http://localhost:18581/admin`, masukkan kata sandi yang dibuat pada prompt, lalu gunakan tombol **Uji sesi pertama** atau **Uji sesi malam** pada banner kuning. Tombol mengikuti jadwal yang tersimpan (jadwal awal: 12 Desember pukul 20.00 atau 23.00 WIB). Anda juga dapat mengisi **Jam simulasi WIB** lalu klik **Atur jam**, termasuk sebelum pembukaan atau setelah penutupan. Jam uji tetap dapat diubah setelah tiket terbit; pengaturan ini tidak mengubah jam Windows/server produksi. Input tanpa waktu manual memakai jam simulasi tersebut. Halaman Top Spender dan admin juga menampilkan tanda MODE UJI COBA.

Coba 3 struk Rp300.000 + Rp700.000 + Rp500.000, masukkan antrean, mulai lalu selesaikan permainan. Beralih ke sesi malam: member perlu struk baru dengan waktu setelah 22.00. Kuota dan struk uji tetap disimpan setelah restart; gunakan member code uji baru untuk mengulang skenario. Data uji tidak dipindahkan ke acara asli. Kontrol pergantian sesi tidak tersedia di server produksi.

Untuk acara asli, hentikan server uji dengan Ctrl+C lalu jalankan `python server.py` dengan PORT yang biasa dipakai (contoh 18580). Mode normal tetap memakai database acara asli. Jam Windows/server harus benar agar pembatasan tanggal dan sesi sesuai. Opsi `--test-database` tersedia untuk runner pengujian otomatis; aplikasi menolak jika menunjuk database produksi.

## Satu jadwal acara

Setelah login, buka **Jadwal acara · Top Spender & Typhoon** di admin utama. Isi **Mulai acara** dan **Selesai acara**, lalu simpan sekali. Waktu selesai yang sama digunakan untuk batas input struk, countdown publik dan penutupan Typhoon. Semua waktu memakai WIB. Jadwal tetap dapat diubah setelah tiket terbit; riwayat, antrean dan kuota tetap terikat acara yang sama.

Kesempatan tambahan Typhoon tetap mulai **22.00 WIB** pada tanggal acara selama acara masih berlangsung. Struk untuk kesempatan ini wajib baru dan setelah 22.00; kuota yang sudah dipakai tidak diulang saat jadwal atau jam uji digeser. Tidak ada form jadwal Typhoon atau timer terpisah. Waktu mulai/selesai, syarat dan status member ada di satu dashboard admin.

Pada upgrade, batas pengumpulan lama dipakai sebagai waktu selesai utama jika masih sesuai rentang mulai; riwayat tiket dan identitas acara dipertahankan. Jam pergantian kesempatan disesuaikan menjadi 22.00 sesuai ketentuan terbaru. Server produksi memakai jam sebenarnya; jam simulasi hanya tersedia di mode uji dengan database terpisah.

## Alur admin

1. Login di `/admin` menggunakan kata sandi server.
2. Masukkan **member code sekali**. Nama terdaftar otomatis terisi dan tidak dapat ditimpa. Untuk member baru, lengkapi nama depan. Poin dan riwayat Typhoon langsung diperiksa pada panel di samping formulir.
3. Isi tenant, nomor struk asli, nominal minimal **Rp300.000**, dan pilih **Non-jewel** atau **Jewel**. Gunakan **Tambah struk** untuk memasukkan sampai **3 struk sekaligus**, tanpa mengulang nama/member. Klik **Simpan … struk & validasi**. Semua struk dalam satu input disimpan atomik: jika satu struk tidak valid/duplikat, seluruh input ditolak. Waktu otomatis memakai server; buka **Waktu struk otomatis → ubah bila berbeda** untuk mencocokkan jam asli, terutama sesi malam. Poin dan kelayakan Typhoon langsung diperbarui. Gunakan **Member berikutnya** saat berganti pelanggan.
4. Leaderboard mengambil data terbaru setiap 3 detik tanpa memuat ulang halaman atau mengulang animasi saat data tidak berubah.

Nominal transaksi dan total per member dibatasi Rp999.999.999. Peringkat menampilkan 15 member dengan poin tertinggi dari struk yang memenuhi minimum dan sudah berkategori; poin sama diurutkan menurut member code. Nominal rupiah tidak menjadi penentu urutan saat poin sama. Riwayat admin menampilkan 100 transaksi terakhir dengan waktu sesuai zona perangkat. Nama depan maksimal 40 huruf (boleh apostrof/tanda hubung); member code maksimal 24 huruf/angka/tanda hubung. Sesi admin berakhir setelah 12 jam atau ketika server restart.

Permintaan simpan memakai ID transaksi unik. Jika koneksi terputus saat menyimpan, gunakan kembali data di formulir dan klik simpan lagi; server memastikan ID yang sama tidak tercatat dua kali. Data permintaan yang belum terkonfirmasi dipertahankan di tab admin melalui sessionStorage. Ini tidak menyimpan kata sandi. Jangan mengubah input transaksi yang belum terkonfirmasi sampai hasilnya diketahui.

Saat server tidak terjangkau, leaderboard mempertahankan data terakhir dan menandainya **KONEKSI TERPUTUS**; sinkronisasi dilanjutkan otomatis setelah koneksi pulih. Status LIVE menunjukkan keberhasilan pengambilan data, bukan integrasi langsung dengan POS/kasir.

## Typhoon dan admin terpadu

Satu input struk digunakan untuk Top Spender dan pemeriksaan Typhoon. Top Spender memakai minimum Rp300.000 **per struk**; Non-jewel Rp50.000 per poin dan Jewel Rp500.000 per poin. Menerbitkan tiket Typhoon tidak menambah atau mengurangi poin tersebut.

1. Saat server dijalankan, aturan awal mengikuti keputusan penyelenggara: **12 Desember 2026, struk malam wajib belanja mulai 22.00 WIB, setiap struk minimal Rp300.000 untuk kedua program, dan member pertama datang setelah 22.00 hanya mendapat satu kesempatan malam**. Lihat di **Admin → Jadwal acara · Top Spender & Typhoon**. Pengaturan yang sudah tersimpan dipertahankan. Tanggal dan jam acara dapat diubah kapan saja; ketentuan kuota dikunci setelah tiket pertama.
2. Simpan 1–3 struk di formulir **Input pembelanjaan**. Identitas wajib berisi tenant dan nomor struk asli; waktu terisi otomatis dari server jika tidak dikoreksi. Cocokkan jam asli untuk memastikan syarat setelah 22.00. Nominal dan poin berasal dari transaksi yang sama.
3. Panel member langsung menampilkan **Bisa ikut Typhoon**, **Menunggu**, **Sedang bermain**, atau **Sudah bermain**, beserta riwayat per sesi dan kekurangan belanja. Syarat lengkap selalu terlihat. Sistem menyarankan **1–3 struk berbeda** yang memenuhi ketentuan, milik member yang sama, pada tanggal acara dan belum dipakai. Jika perlu, buka **Struk untuk Typhoon** untuk mengubah pilihan. Pilihan manual tidak direset oleh polling.
4. Total minimal **Rp1.500.000** mengaktifkan **Masukkan antrean Typhoon** pada panel member yang sama. Kuota dan struk dikunci atomik saat tiket dibuat, bukan saat game selesai. Kelebihan nominal pada tiket tidak menjadi saldo untuk tiket berikutnya; seluruh struk terpilih sudah terpakai.
5. Petugas menekan **Mulai bermain**, kemudian **Selesaikan permainan** langsung di panel member, atau memakai tombol pada antrean di halaman yang sama. Urutan menunggu → bermain → selesai tercatat dalam audit; tiket selesai tidak bisa diaktifkan ulang. Jika response penerbitan hilang, tombol periksa ulang memakai ID permintaan yang sama sehingga tidak membuat tiket kedua.
6. Ringkasan, poin/pemenang, total member/struk, serta antrean bermain/selesai ada pada halaman yang sama. **Unduh data & QR → Tiket Typhoon & struk** mengekspor seluruh tiket beserta struk terkait, satu baris per struk. CSV transaksi juga mencantumkan identitas struk dan ID tiket Typhoon; CSV member tetap memuat seluruh poin.

Jadwal awal sesi pertama adalah **12 Desember 00.00–22.00 WIB**; sesi tambahan **22.00 sampai sebelum 00.00 WIB hari berikutnya**. Admin dapat mengubah waktu mulai dan penutupan, termasuk memperpanjang melewati tengah malam. Sesi tambahan selalu dimulai pukul 22.00 WIB. Jam server menentukan sesi, bukan jam laptop petugas. Setiap member maksimal satu tiket per kesempatan, di seluruh perangkat. Sesi malam selalu memerlukan struk lain yang belum pernah dipakai Typhoon; struk sesi sebelumnya tidak dapat digunakan kembali. Hanya ketentuan kuota yang dikunci setelah tiket pertama. Mengubah jadwal, tanggal, atau memundurkan jam uji tidak menghapus antrean/riwayat atau membuka kembali kuota member yang sudah digunakan. Tiket yang sudah terbit masih dapat diselesaikan setelah penutupan, tetapi tiket baru ditolak.

Nomor struk aktif dibuat unik secara menyeluruh, termasuk jika tenant, tanggal, atau member berbeda. Kapital, spasi dan bentuk Unicode kompatibel dinormalisasi; tanda baca tetap dibedakan. Form memeriksa nomor ganda dalam 1–3 struk dan terhadap database sebelum menyimpan. Pemeriksaan server dan trigger database tetap berlaku saat dua admin menyimpan bersamaan. Data lama dengan nomor ganda dipertahankan dan ditandai untuk diperiksa, tanpa menghapus transaksi otomatis. Member code dinormalisasi ke huruf besar dan terikat nama yang sudah tercatat. Struk lama tanpa identitas tidak dianggap siap Typhoon sampai diverifikasi; verifikasi tidak menambah struk atau poin. Petugas tetap perlu mencocokkan kartu member dan struk asli: aplikasi belum tersambung ke CRM/POS, sehingga tidak memverifikasi identitas nyata atau mendeteksi nomor/tenant palsu yang sengaja diubah.

Layar Typhoon terpisah dihapus. Route lama `/typhoon` dialihkan ke Top Spender. Pemeriksaan kelayakan, tiket dan antrean permainan fisik tetap tersedia pada admin utama; tidak ada simulasi mesin atau hadiah acak.

Uji alur browser Typhoon dengan database sementara dan jam acara deterministik:

```sh
node tests/typhoon_browser.cjs
```

## Data dan deployment

Database default: `.data/leaderboard.sqlite3` (diabaikan Git). `DATABASE_PATH` dapat menunjuk penyimpanan persisten lain. Restart proses tidak menghapus pembelanjaan. Jangan menaruh database di storage sementara untuk penggunaan acara. Backup SQLite menggunakan SQLite backup API atau hentikan server sebelum menyalin seluruh file database beserta WAL yang relevan.

Untuk akses Internet, letakkan server di belakang reverse proxy HTTPS dan tetapkan `COOKIE_SECURE=1`. Gunakan satu instance aplikasi dengan volume SQLite persisten; jangan menjalankan banyak instance dengan database terpisah. Sesi disimpan di memori dan tidak bertahan setelah restart. Route statis dibatasi sehingga source server, database, dan file tersembunyi tidak dipublikasikan. Login dibatasi 10 percobaan per alamat IP dalam 5 menit; gunakan rate limiting reverse proxy jika banyak admin berada di balik satu proxy.

Aplikasi belum di-deploy ke hosting publik. Tidak ada integrasi POS otomatis atau import. Pembatalan transaksi tersedia melalui riwayat admin dan disimpan sebagai audit. Semua transaksi di database ini adalah untuk satu acara Midnight Sale tersebut.

## Menghapus transaksi yang salah

Buka **Riwayat transaksi**, cari nomor struk/member/nama, lalu klik **Hapus** pada transaksi tersebut. Periksa ringkasan, isi alasan, dan klik **Batalkan transaksi**. Poin struk dikeluarkan dari total, urutan Top 15 dihitung ulang, dan layar publik mengikuti pembaruan dalam sekitar tiga detik. Jika seluruh struk member dibatalkan, member keluar dari ranking, sedangkan identitas member tetap tersimpan.

Pembatalan bersifat pencatatan status, bukan penghapusan jejak. Centang **Tampilkan yang dibatalkan** untuk melihatnya kembali. CSV transaksi memuat status, waktu, alasan dan poin awal; kolom **Poin Struk** menjadi 0 pada transaksi yang dibatalkan. CSV member menghitung transaksi aktif saja. Permintaan ulang setelah koneksi terputus tidak membatalkan dua kali atau menghidupkan struk kembali. Nomor struk yang sudah dibatalkan boleh dimasukkan ulang sebagai koreksi; hanya satu transaksi aktif per nomor diperbolehkan.

Jika struk sudah dipakai Typhoon, kuota dan riwayat permainan tetap tercatat. Tiket diberi tanda **Perlu pemeriksaan**; tiket menunggu tidak dapat dimulai. Permainan yang sudah berlangsung boleh diselesaikan dan permainan selesai tetap menjadi riwayat. Nomor fisik yang pernah dipakai Typhoon tidak dapat dipakai lagi untuk tiket lain, termasuk setelah pembatalan dan input koreksi. Aplikasi tidak otomatis menerbitkan tiket pengganti atau mengulang kuota.

## Pengujian

```sh
python3 -m pip install -r requirements.txt
python3 -m unittest discover -s tests -v
```

Menguji autentikasi, perlindungan request lintas situs, file privat, validasi, akumulasi, pengurutan, penyimpanan, dan permintaan duplikat bersamaan. Gunakan database terpisah untuk pengujian; jangan mengisi database acara dengan data demo.

## Countdown dan Top 15

Countdown besar memakai **waktu selesai dari jadwal utama**, tersinkron dengan jam server setiap tiga detik. Pada lima menit terakhir, angka dan panel mendapat penanda mendesak dengan animasi **detak jantung** membesar-normal secara berulang. Animasi berhenti saat waktu habis. M menjeda motion tanpa menghentikan hitungan waktu; reduced motion tetap dihormati. Jika koneksi terputus, waktu tetap berjalan dari sinkronisasi valid terakhir dan status offline terlihat.

Layar menampilkan **15 peringkat tertinggi**: tiga podium dan peringkat 4–15. Tiga puluh peserta atau lebih tetap tersimpan penuh pada admin/CSV; peringkat di luar 15 tidak dianggap pemenang pada layar publik. Jika isi lebih tinggi dari area ranking, viewport menggulir turun perlahan sekitar 24 piksel/detik, berhenti sejenak di bawah, lalu naik kembali sampai podium. Header, countdown dan bingkai tetap terlihat. Interaksi manual memberi jeda delapan detik. M, tab tersembunyi, atau reduced motion menghentikan auto-scroll; gulir manual tetap tersedia.

Bingkai couture baru memakai aset PNG transparan hasil generasi: versi landscape dan portrait, dengan relief emas, navy/ruby, beruang, kuda mainan, hadiah, salju dan lampu hangat. Browser memilih aset portrait untuk semua layar dengan rasio lebar:tinggi ≤ 1:1, termasuk 4:5 dan 9:16. Hiasan atas dan bawah memakai lebar responsif serta tinggi otomatis sesuai rasio asli gambar; rel samping CSS menyesuaikan tinggi layar, sehingga beruang, pita dan hadiah tidak ditarik/gepeng saat berganti orientasi. Lampu emas menyala bergantian, enam medali salju berputar pelan, dan jejak cahaya bergerak di rel. Dekorasi tambahan beruang/hadiah di bawah bergerak lembut; semua gerakan mengikuti M/reduced motion. Area ranking dipisahkan dari scenery agar data tidak tertutup. Aset berada di `assets/luxury-frame-wide.png`, `assets/luxury-frame-portrait.png`, dan `assets/luxury-toy-cluster.png`; tata panggung di `festival.css`, frame adaptif di `frame.css`, scroll di `scroll.js`.

### 30 peserta dummy

Jalankan `python server.py --uji-coba`, login di `http://localhost:18581/admin`, lalu klik **Isi 30 peserta dummy** pada banner kuning. Tiga puluh member DEMO-001 sampai DEMO-030 dibuat dengan struk dan poin yang sah; Top 15 langsung muncul di layar publik pada port yang sama. Klik ulang tidak menggandakan data. Data uji yang sudah ada tetap dipertahankan, sehingga total member dapat melebihi 30. Data dummy tidak tersedia pada server produksi dan tidak ditambahkan otomatis ke database acara asli.

Uji visual dan perilaku gulir/countdown dengan `node tests/leaderboard_festival.cjs`.

## Download data dan QR publik

Admin memiliki tombol **Unduh semua transaksi** dan **Unduh rekap per member**. Ekspor CSV mencakup semua data yang sudah tersimpan saat query dijalankan, bukan hanya 100 transaksi terakhir atau 15 besar. CSV berformat UTF-8 BOM agar nama Indonesia terbaca di Excel; angka berupa rupiah bulat tanpa pemisah ribuan. Jika Excel tidak memisahkan kolom secara otomatis, gunakan Data → From Text/CSV dan pilih delimiter koma. Waktu tersedia dalam UTC dan WIB. Nilai teks yang dapat dianggap rumus oleh spreadsheet diberi apostrof; kode numerik dengan nol di depan juga diberi apostrof untuk mempertahankan nol tersebut.

CSV adalah arsip/tabulasi, bukan backup database yang bisa langsung di-restore aplikasi. Riwayat belum memiliki fitur import. File yang selesai diunduh tidak ikut berubah saat ada transaksi baru; ekspor lagi untuk snapshot terbaru. Semua ekspor dan QR admin memerlukan login.

QR dibuat lokal pada server dengan `qrcode==8.2`; tidak mengirim URL ke layanan QR pihak ketiga. Server memakai `PUBLIC_URL` jika diatur, atau `RENDER_EXTERNAL_URL` yang disediakan Render. Hanya origin HTTPS tanpa path/query yang diterima. Tanpa alamat publik yang valid, admin menampilkan petunjuk hosting dan tidak membuat QR localhost. QR mengarah ke `/`, tidak mengandung kredensial admin. Saat ganti domain, unduh dan cetak ulang QR. Tautan videotron memakai `/?display=screen`.

Konfigurasi Render dan langkah aktivasi ada di [DEPLOY_RENDER.md](DEPLOY_RENDER.md). QR tidak menyediakan internet: laptop admin, HP pelanggan, dan videotron boleh memakai jaringan berbeda tetapi tetap membutuhkan koneksi internet ke URL hosting yang sama.

## Aturan poin dan minimum struk

Minimum baru **Rp300.000 per struk** berlaku untuk kedua program. Input baru di bawah minimum ditolak; jangan menjumlahkan struk kecil menjadi satu nominal agar lolos minimum. Data lama di bawah minimum tetap tersimpan dengan 0 poin dan tidak dapat dipakai Typhoon.

| Pilihan | Cakupan | Tarif 1 poin | Contoh 1 struk Rp300.000 |
| --- | --- | --- | --- |
| Non-jewel | F&B dan Fashion | Rp50.000 | 6 poin |
| Jewel | Diamond/perhiasan, jam tangan mewah/luxury, elektronik | Rp500.000 | 0 poin |

Tidak ada pilihan subkategori tambahan. Poin dibulatkan ke bawah **per struk**, lalu dijumlahkan per member; sisa rupiah tidak digabung. Struk Jewel Rp500.000 mendapat 1 poin. Struk Jewel Rp300.000 tetap sah tetapi mendapat 0 poin. Nominal valid tetap dapat digabung untuk kelayakan Typhoon.

Typhoon memerlukan total **minimal Rp1.500.000 dari maksimal 3 struk**, masing-masing minimal Rp300.000. Contoh Rp300.000 + Rp300.000 + Rp900.000 memenuhi syarat; empat struk masing-masing Rp400.000 tidak memenuhi karena hanya tiga yang boleh dipilih. Satu struk Rp1.500.000 juga memenuhi syarat. Struk terpakai Typhoon tetap dihitung pada Top Spender, tetapi tidak dapat dipakai untuk tiket Typhoon lain.

Perubahan minimum diterapkan pada perhitungan seluruh data tersimpan: struk lama Rp300.000–Rp499.999 yang sebelumnya 0 poin kini dihitung sesuai tarif. Nominal, identitas, dan tiket yang sudah terbit dipertahankan. Kategori lama F&B/Fashion direkap sebagai Non-jewel; Perhiasan/Elektronik/Luxury sebagai Jewel. CSV transaksi mencantumkan jenis, kategori, tarif, poin, ID input bersama untuk 1–3 struk, serta ID tiket Typhoon jika dipakai.

### Update database lama

Backup database terlebih dahulu, hentikan proses, jalankan `git pull origin main`, instal dependency dengan `python -m pip install -r requirements.txt`, lalu mulai lagi `python server.py`. Startup menambah kategori, identitas struk, dan tabel tiket Typhoon tanpa menghapus atau menebak transaksi lama. Struk lama tetap menghasilkan poin sesuai kategori; agar bisa dipakai Typhoon, cocokkan identitasnya melalui **panel status member → Verifikasi struk lama**. Muat ulang tab admin dan semua layar leaderboard setelah update.

Bagian **Periksa transaksi lama** pada halaman admin menampilkan 100 struk belum berkategori per batch. Cocokkan nama, member code, nominal, dan waktu dengan struk asli, lalu pilih kategori. Batch berikutnya muncul otomatis. Penetapan kategori tetap dapat dilakukan setelah timer ditutup karena hanya memperbarui metadata transaksi yang sudah tercatat. Kategori yang sudah ditetapkan tidak bisa diganti melalui UI ini. Struk di bawah minimum tetap 0 poin. Transaksi belum berkategori tidak dihitung menjadi poin dan ditandai dalam ekspor; selesaikan pemeriksaan sebelum acara.

Versi ini tetap menggunakan Python/SQLite. Migrasi Vercel/Firebase belum dilakukan.

### Pilihan Jewel / Non-jewel

Setiap kartu struk hanya memiliki dua pilihan tarif, tanpa dropdown lain: **Non-jewel (F&B/Fashion)** dan **Jewel (perhiasan/jam mewah/elektronik)**. Keduanya dapat dicampur dalam satu input tiga struk. Identitas member diisi sekali. CSV dan rekap memakai pengelompokan yang sama dengan server, termasuk data Elektronik/Luxury dari versi lama.

## Tampilan poin dan pembaruan halaman

Podium dan tabel publik menampilkan poin (contoh `10 poin`), tanpa memformat skor sebagai rupiah. Jika API mengirim poin kosong/tidak valid, tampilan mempertahankan data valid terakhir dan menampilkan **DATA POIN BELUM SESUAI**; nominal rupiah tidak pernah ditebak menjadi poin. Format tampilan tidak menghasilkan `RpNaN` atau menyamarkan data invalid sebagai 0 poin.

Server memberi HTML dan API penanda versi yang sama, menambahkan versi pada URL script, dan menonaktifkan cache file statis. Tab yang sudah memakai mekanisme versi ini akan memuat ulang otomatis bila server menjalankan versi tampilan baru, dengan mode videotron dan jeda animasi dipertahankan. Setelah update dari versi lama yang masih menampilkan `RpNaN`, tetap perlu hentikan server, `git pull origin main`, jalankan `python server.py`, lalu **Ctrl+F5 sekali** di semua layar. Tab versi lama belum memiliki mekanisme pembaruan tersebut.

Tema **Joy Factory Through The Night** memakai latar navy malam, kartu pemenang ivory/emas, dan angka poin besar. Halaman publik hanya menampilkan informasi leaderboard, indikator koneksi, serta timer ringkas jika diaktifkan. Hero promosi, ticker, tanggal dekoratif dan teks footer sudah dihilangkan. Dekorasi pabrik mainan berada di bawah panel data. Satu peserta ditempatkan di tengah; layout menyesuaikan dua/tiga peserta dan daftar peringkat berikutnya. Pesan tambahan hanya muncul saat data/koneksi bermasalah atau pengumpulan ditutup.

Aset aktif memakai enam pose beruang asli dari Bear.zip kiriman pengguna, rumah pabrik baru di kiri bawah, serta ornamen bola SVG awal yang kini bercahaya. Podium, pendamping judul, dan dekorasi bawah menggunakan pose beruang yang berbeda; mahkota, bintang, dan detail arsitektur memakai SVG orisinal. Semua aset dilayani oleh server aplikasi. Dekorasi dan salju berada di belakang panel data yang solid.

Tekan **M** untuk jeda/putar animasi, **R** untuk mengulang sequence pembuka, **F** untuk fullscreen pada browser yang mendukung. Untuk menampilkan tombol operator, tambahkan `?controls=1` atau `?display=screen&controls=1`. Secara default tombol tersembunyi dari layar pelanggan. Jeda animasi tidak menghentikan sinkronisasi poin. Pengaturan reduced motion perangkat tetap didukung.

Admin memakai satu halaman: formulir pembelanjaan dan status member berdampingan di desktop, tersusun vertikal di HP. Pilihan Jewel/Non-jewel, pratinjau poin, seluruh syarat program, antrean dan peringkat tetap tersedia. Riwayat, jadwal acara, verifikasi data lama dan unduhan dapat dibuka tanpa berpindah halaman. Status member disinkronkan setiap tiga detik, termasuk bila petugas lain memulai atau menyelesaikan permainan. Pergantian kode langsung menonaktifkan tindakan member sebelumnya; response lookup yang terlambat tidak boleh mengganti customer yang sedang dipilih.

## Pengujian browser opsional

Runtime produksi hanya memerlukan Python dan `requirements.txt`. Untuk pengujian UI saja, gunakan Node.js dan Playwright:

```sh
npm install --no-save --package-lock=false playwright
npx playwright install chromium
node tests/browser_smoke.cjs
node tests/leaderboard_festival.cjs
node tests/portrait_frame.cjs
node tests/ledger_browser.cjs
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


### Videotron portrait

Gunakan URL layar publik dengan `?display=screen`, lalu atur orientasi/resolusi melalui perangkat videotron atau Windows. Tampilan menyesuaikan rasio area browser; layar portrait memakai susunan podium di atas daftar peringkat, dengan ukuran judul, poin dan countdown mengikuti lebar layar. Tombol F/F11 dapat digunakan untuk layar penuh. Aplikasi tidak memutar layar melalui CSS.

Regresi frame diperiksa oleh `tests/portrait_frame.cjs` pada 14 ukuran: HP, 4:5, 3:4, 9:16, portrait 4K, hampir persegi, sangat tinggi, dan landscape. Pengujian membandingkan skala horizontal/vertikal ilustrasi, memeriksa medali tetap bulat dan utuh, area ranking tidak terhalang, peringkat 15 tetap tersedia, serta pause/reduced motion. PNG frame asli tetap utuh dan tidak digambar ulang.
