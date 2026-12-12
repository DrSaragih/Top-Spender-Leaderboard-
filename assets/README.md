# Aset Joy Factory Through The Night

## Aset dari Bear.zip

Ketujuh PNG kiriman pengguna disalin langsung ke `assets/bears` tanpa crop, konversi, atau perubahan piksel. Nama disederhanakan untuk URL aplikasi. Manifest `bears/manifest.json` mencatat nama asal ZIP, dimensi, dan SHA-256 setiap file.

| File | Isi | Pemakaian |
| --- | --- | --- |
| `bears/bear-wave.png` | Beruang berdiri melambai | Podium pertama |
| `bears/bear-jump.png` | Beruang melompat | Podium kedua |
| `bears/bear-dance.png` | Beruang menari dengan satu kaki terangkat | Podium ketiga |
| `bears/bear-candy.png` | Beruang membawa candy cane | Disimpan; figur bawah diganti komposisi couture |
| `bears/bear-gift.png` | Beruang duduk memegang hadiah | Disimpan; figur bawah diganti komposisi couture |
| `bears/bear-cozy.png` | Beruang berbaring santai | Pendamping judul dan layar kosong |
| `bears/festive-ornaments.png` | Trio ornamen ruby/navy/ivory | Disimpan sebagai aset versi sebelumnya; ornamen aktif memakai SVG awal |

Enam beruang berukuran 1254 × 1254 px; ornamen 1536 × 1024 px. Transparansi asli dipertahankan. Arsip sekitar 14 MiB dipertahankan lengkap. Enam figur beruang (sekitar 12 MiB) dimuat sekali per halaman; perubahan poin memakai gambar yang sudah dimuat. Trio ornamen PNG tidak dimuat oleh halaman aktif.

## Aset pendukung aktif

- `joy-left-factory.png`: aset rumah pabrik baru, 1774 × 887 px, PNG transparan sekitar 1,94 MiB. Cottage navy/emas dengan atap bersalju, jendela hangat berisi mainan/beruang, pintu ruby, sayap workshop beroda gigi, dan pohon kecil. Dibuat dengan generator gambar yang tersedia dan disalin tanpa perubahan piksel dari `/workspace/generated_images/exec-9651c063-3599-44dd-9f7b-e39bcff6b38f.png`. Ditampilkan utuh di kiri bawah.
- `joy-crown.svg`, `joy-sparkle.svg`: mahkota podium dan bintang dekoratif.
- `joy-bauble.svg`: ornamen awal yang dipakai kembali sebagai tiga bola ruby, navy, dan ivory. CSS memberi warna lacquer, pantulan bergerak, halo hangat, dan kilau bergantian; SVG sumber tetap utuh.
- `joy-clockwork.svg`, `joy-workshop.svg`: roda gigi serta arsitektur rumah/pabrik di belakang panel.

Rumah baru dibuat dengan generator gambar dan SVG ditulis langsung. Enam beruang aktif memakai file Bear.zip pengguna. Tidak ada ketergantungan runtime pada layanan gambar/editor pihak ketiga.

## Font judul

`fonts/GreatVibes-Regular.ttf` adalah Great Vibes dari Google Fonts, dipakai pada wordmark kaligrafi Top Spender. Font dilayani langsung oleh server aplikasi; lisensi SIL Open Font License disertakan di `fonts/GreatVibes-OFL.txt`. Sumber: https://github.com/google/fonts/tree/main/ofl/greatvibes

Berkshire Swash dari desain sebelumnya tetap disimpan sebagai font cadangan, beserta lisensinya di `fonts/OFL.txt`.

## Motion dan penyajian

Figur PNG digerakkan sebagai satu kesatuan: ayunan beruang melambai, pantulan lembut pada pose melompat, goyangan pose menari, gerak membungkuk saat pergantian juara, serta kilau di sekitar hadiah. Tiga bola SVG awal berayun perlahan dengan halo, pantulan yang menyapu permukaan, dan sembilan kilau kecil. Seluruh efek memakai CSS, tanpa loop JavaScript per frame. Gambar PNG tidak memiliki bagian tubuh yang dianimasikan terpisah.

`motion.js` mengunduh dan mendekode setiap figur PNG sekali per halaman, lalu menggunakan object URL yang sama pada semua salinan dan pembaruan peringkat. Kegagalan pemuatan dicoba lagi dengan jeda bertahap hingga satu menit; koneksi pulih juga memicu percobaan ulang. Placeholder dekoratif dipakai selama gambar belum siap, tanpa menyembunyikan nama atau poin. SVG yang digandakan memakai ID gradient/clip unik.

Latar di `christmas.css` berisi aurora, bokeh emas, pita cahaya lengkung, gugusan lampu membentuk pohon, jejak cahaya, sorot panggung, dan salju. Jumlah elemen tetap: 24 bokeh, 84 titik pohon dan 36 salju. Detail dikurangi pada HP. Tidak ada loop JavaScript per frame atau pembuatan partikel terus-menerus. Semua dekorasi berada di belakang panel data yang solid. Tinggi rumah dibatasi agar tidak tertutup panel peringkat. Rumah berada di kiri, beruang candy cane di tengah pada layar besar, dan beruang hadiah di kanan. Tablet menyembunyikan beruang tengah, sedangkan HP menyembunyikan kedua figur bawah agar rumah dapat tampil lebih besar dan utuh. Posisi bola diskalakan untuk setiap layar agar tidak terpotong secara horizontal.

M menjeda seluruh motion. Reduced motion menghentikan animasi dan menyembunyikan salju, bokeh, jejak cahaya serta kilau, termasuk kilau bola. Halo tetap berupa cahaya statis saat reduced motion aktif. Tab tersembunyi menjeda animasi dan membatalkan sequence/partikel sementara. R mengulang pembuka tanpa mengubah poin atau timer. Sequence pembuka 2,4 detik, kenaikan poin 1,4 detik, pergantian juara 3,4 detik.

## Aset versi sebelumnya

`joy-bear-factory.png`, `joy-plush-bear.png`, `joy-crystal-globe.png`, `joy-couture-gifts.png`, `joy-factory-parade.png`, `joy-robot.svg`, `joy-train.svg`, `joy-gift.svg`, `joy-bear.svg`, `joy-tree.svg`, `joy-snowglobe.svg`, dan `joy-moon.svg` dipertahankan sebagai berkas lama, tetapi tidak dimuat oleh halaman aktif. Robot vektor, bola salju vektor, dan kereta yang melintas sudah dihapus dari komposisi.

## Panggung besar dan motion baru

`presentation.css` mengatur ruang judul, panel poin, dan scenery sebagai elemen dalam alur halaman. Rumah berada dalam `.house-display` dengan rasio 2:1 dan ruang khusus di bawah peringkat; tampak sekitar 40–50% lebih besar daripada desain sebelumnya pada viewport utama. Pada signage 1280 × 720 dan 1920 × 1080, seluruh peringkat serta scenery tetap muat tanpa scroll. HP boleh menggulir daftar hingga scenery.

Judul memakai kaligrafi Great Vibes dengan gradasi emas bergerak, garis dekoratif SVG yang tergambar saat pembuka, dan empat kilau kecil. Gambar rumah tetap utuh; cahaya jendela, enam kepulan uap cerobong, dan empat titik cahaya ditambahkan sebagai lapisan CSS. Pembuka menggerakkan rumah masuk secara lembut; pergantian juara juga memberi respons pada kilau judul dan cahaya rumah. Tidak ada perubahan piksel pada PNG. Semua efek mengikuti M, tab tersembunyi, dan reduced motion; pengaturan jeda juga meliputi pseudo-element halo podium.

## Bingkai Toy Factory

`toy-factory-gate.svg` dan `toy-factory-finial.svg` adalah SVG orisinal untuk bingkai panggung Top Spender: kuningan, ruby, navy dan bentuk bintang/mainan. Semua geometri dibuat khusus di repository ini, tanpa gambar eksternal. Pilar dan kilau lampu dirender oleh CSS, mengikuti pause dan reduced motion. Aset beruang Bear.zip tetap tidak berubah.


## Bingkai couture hasil generasi

Magnific tidak tersedia pada sesi pembuatan ini. Tiga aset baru dibuat terlebih dahulu menggunakan generator gambar yang tersedia, kemudian disalin utuh tanpa perubahan piksel:

| Aset | Dimensi | Sumber hasil generasi |
| --- | --- | --- |
| `luxury-frame-wide.png` | 1672 × 941 RGBA | `exec-8342e79a-2342-404b-b6d7-71fcc6d990df.png` |
| `luxury-frame-portrait.png` | 941 × 1672 RGBA | `exec-174c2601-95ac-48e8-a5ad-6f78d374e206.png` |
| `luxury-toy-cluster.png` | 1536 × 1024 RGBA | `exec-b9efcd06-0b75-40bb-9d09-6e1832f14779.png` |

Frame berisi beruang plush, lampu pabrik, roda gigi, relief emas, pita ruby, paket navy dan salju, dengan pusat transparan. `<picture>` memilih frame portrait untuk semua rasio maksimal 1:1. Komposisi tambahan berisi beruang, hadiah, lonceng dan kuda mainan; rumah tetap di kiri bawah dengan tinggi dibatasi agar utuh. CSS memberi halo hangat, kilau bergantian serta ayunan pelan tanpa mengubah piksel aset. M, tab tersembunyi dan reduced motion menghentikan gerakan. Seluruh berkas dilayani lokal oleh aplikasi; tidak memerlukan kuota layanan gambar saat acara.

Bingkai SVG sebelumnya tetap disimpan sebagai arsip. Figur candy/gift asli juga tetap disimpan tanpa perubahan, namun tidak ditampilkan pada scenery aktif. Spesifikasi panggung/scroll terbaru ada di `festival.css` dan `scroll.js`.


## Frame portrait tanpa distorsi

`frame.css` menyusun bagian atas dan bawah PNG frame sebagai dua area dekorasi dengan gambar berasio intrinsik (`width:100%; height:auto`). Mask CSS menyatukan keduanya dengan rel navy/emas yang dapat memanjang. Bagian beruang, rumah, pita dan hadiah tidak diskalakan berbeda pada sumbu X/Y; file PNG tetap tanpa perubahan piksel. Ukuran dan susunan ranking mengikuti orientasi layar, termasuk videotron portrait dengan lebar di atas breakpoint tablet.

`joy-factory-medallion.svg` adalah aset vektor orisinal yang ditulis khusus di repo: medali kuningan, enamel navy, roda gigi dan kristal salju. Enam salinan eksternal SVG mempertahankan bentuk persegi/bulat; rel juga memuat 24 lampu dan dua jejak cahaya dalam jumlah tetap. CSS menggerakkan putaran medali, urutan cahaya lampu dan jejak sinar, tanpa penambahan partikel atau loop JS. Seluruh motion berhenti saat M, tab tersembunyi, atau reduced motion aktif. Tidak ada ketergantungan layanan gambar baru.

## QR publik pada leaderboard

`leaderboard-qr.svg` dibuat dengan encoder QR standar (error correction M, 33 modul, quiet zone 4 modul) untuk `https://joy-factory-top-spender.vercel.app/`. Bingkai navy/emas dirender oleh CSS; kode sendiri hitam di atas putih, tidak diputar atau dianimasikan. Ukuran dan ruang footer mengikuti layar, termasuk HP dan videotron portrait. Tautan QR juga dapat diklik. Berkas ikut build statis, allowlist server dan hash versi tampilan.
