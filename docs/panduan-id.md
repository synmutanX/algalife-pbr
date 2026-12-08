# Panduan Bahasa Indonesia

**Apa ini:** panduan singkat untuk mencoba AlgaLife PBR, membaca dashboard, dan memahami data simulasi.
**Untuk siapa:** warga, guru, siswa, dan anggota koperasi yang ingin tahu cara kerja alat ini, tanpa latar belakang pemrograman.

**Status penting:** proyek ini masih tahap simulasi dan desain hardware. Belum ada reaktor
fisik yang dibangun atau diuji. Semua data contoh di panduan ini adalah data simulasi,
bukan hasil pengukuran dari alat nyata.

## 1. AlgaLife PBR itu apa?

AlgaLife PBR adalah photobioreactor murah dan portabel untuk menanam mikroalga, misalnya
Spirulina atau Chlorella, di atap rumah, sekolah, atau koperasi kecil.

Photobioreactor (PBR) adalah wadah tertutup untuk menumbuhkan mikroalga. Alat ini dirancang
untuk mencatat kondisi yang penting bagi pertumbuhan:

- cahaya,
- suhu,
- pH (tingkat keasaman),
- optical density (OD, ukuran kekeruhan kultur, yaitu air tempat alga tumbuh),
- CO2 (opsional, kalau sensor CO2 dipasang).

Data disimpan dalam format terbuka. Artinya, satu pembacaan menjadi satu baris dengan
delapan kolom yang sudah didokumentasikan. Pemilik data dapat membuka data itu dengan
spreadsheet atau program lain, memeriksanya, dan menghitung perkiraan CO2 yang terikat.
CO2 yang terikat adalah CO2 dari udara yang diambil alga dan diubah menjadi biomassa
(bahan organik yang terbentuk dari alga).

Yang sudah ada di repositori ini:

- simulator pertumbuhan,
- dashboard dan laporan gambar,
- kalkulator perkiraan hasil,
- desain hardware dan panduan kalibrasi.

Yang belum ada:

- reaktor fisik,
- kalibrasi pada alat nyata,
- data pengukuran nyata.

## 2. Sebelum mulai

Yang perlu disiapkan:

- komputer dengan Python 3.10 atau lebih baru (cek dengan `python --version`),
- terminal (Command Prompt atau PowerShell di Windows),
- koneksi internet untuk memasang paket. Grafik di dashboard memakai Chart.js dari CDN
  (server penyedia file grafik), jadi grafik juga perlu internet. Tanpa internet, tabel
  angka di bawah grafik tetap tampil.

Tidak perlu alat fisik. Semua langkah di bawah hanya memakai simulasi.

Jalankan semua perintah dari folder utama proyek, yaitu folder yang berisi `README.md`
dan folder `pbr/`.

## 3. Mencoba simulator langkah demi langkah

### Langkah 1 — siapkan lingkungan Python

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
```

Di Windows, aktifkan lingkungan dengan:

```text
.venv\Scripts\activate
```

Penjelasan singkat:

- `python -m venv .venv` membuat folder `.venv`. Folder ini berisi Python dan paket
  khusus proyek, supaya tidak mengganggu Python lain di komputer.
- `. .venv/bin/activate` mengaktifkan folder itu untuk terminal saat ini.
- `pip install -e ".[dev]"` memasang paket AlgaLife PBR dan alat pengembangannya.

Kalau perintah `python` tidak ditemukan di Linux, coba `python3` untuk membuat venv.

### Langkah 2 — buat data simulasi tujuh hari

```bash
python -m pbr simulate --device demo-01 --days 7 --db pbr.db --publish
```

Perintah ini menjalankan model pertumbuhan selama tujuh hari dan menyimpan hasilnya
ke file `pbr.db`. Hasilnya kira-kira seperti ini:

```text
Simulated 676 readings for device 'demo-01' (preset=spirulina, days=7.0, seed=0, source=simulated); stored 676 in pbr.db; device published
```

Angka 676 berasal dari 169 titik waktu dikali 4 sensor. Setiap catatan diberi tanda
`source="simulated"`. Tanda ini berarti data berasal dari model, bukan dari pengukuran.

Opsi `--publish` adalah alias yang langsung menetapkan perangkat `demo-01` ke tingkat
`public`. Artinya, data perangkat ini boleh muncul di ekspor publik seperti
`/export.csv`. Lihat bagian 7 untuk tiga tingkat berbagi dan cara menariknya kembali.

### Langkah 3 — jalankan server dan dashboard

```bash
python -m pbr serve
```

Perintah ini menjalankan server lokal, yaitu program yang menyajikan halaman dashboard
dan data di `pbr.db`.

Biarkan terminal ini terbuka. Buka browser ke:

```text
http://127.0.0.1:8000/
```

Tekan Ctrl+C di terminal kalau sudah selesai. Server hanya mendengarkan di komputer
sendiri (127.0.0.1) dan tidak punya login. Jangan buka server ini ke internet publik.

### Langkah 4 — periksa data lewat alamat web (API)

Dengan server masih berjalan, buka terminal lain dan jalankan:

```bash
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/export.csv
```

`/health` menjawab dengan JSON (format teks untuk data) singkat yang menandakan server
hidup. `/export.csv` mengembalikan data dari perangkat yang sudah dipublikasikan dalam
bentuk CSV.

Kalau `curl` tidak tersedia di Windows, buka kedua alamat itu di browser. CSV akan
terunduh sebagai file.

### Langkah 5 — buat gambar laporan

```bash
python -m pbr report --db pbr.db --out docs/img/
```

Perintah ini menulis satu gambar PNG per perangkat, misalnya
`docs/img/demo-01-timeseries.png`. Gambar berisi grafik OD750, suhu, pH, cahaya, dan
perkiraan CO2 kumulatif. Setiap gambar menyatakan bahwa datanya simulasi.

### Langkah 6 — hitung perkiraan hasil

```bash
python -m pbr forecast --volume-l 20 --days 14
```

Perintah ini memperkirakan biomassa dan CO2 untuk reaktor 20 liter selama 14 hari.
Karena tidak ada harga yang diberikan, bagian uang dilewati dan program menulis
`Money: not calculated (no prices supplied)`.

Kalau ingin melihat bentuk bagian uang, berikan harga. Angka di bawah hanya contoh
supaya formatnya terlihat, bukan harga pasar:

```bash
python -m pbr forecast --volume-l 20 --days 14 --biomass-price-per-kg 100000 --electricity-price-per-kwh 1500 --power-w 10 --setup-cost 500000
```

Ganti angka-angka itu dengan harga lokal Anda. Program tidak memakai harga pasar
bawaan. Hasilnya adalah perkiraan, bukan nasihat keuangan.

## 4. Membaca dashboard

Dashboard menampilkan daftar perangkat di database (file data) dan lima grafik untuk
perangkat yang dipilih:

| Grafik | Arti |
| --- | --- |
| Optical density (OD750) | Kekeruhan kultur pada panjang gelombang 750 nm. Nilai naik berarti lebih banyak sel atau partikel yang menghalangi cahaya. |
| Temperature | Suhu kultur dalam derajat Celsius. |
| pH | Tingkat keasaman. Angka lebih rendah berarti lebih asam. |
| Light | Cahaya untuk fotosintesis (PAR) dalam µmol m⁻² s⁻¹. |
| CO2 fixed (cumulative) | Perkiraan CO2 yang terikat, dihitung dari perubahan OD. |

Di bawah grafik CO2 ada tiga angka: rendah, tengah, dan tinggi. Rentang itu berasal dari
asumsi kandungan karbon 45–55 persen, bukan dari pengukuran gas. Hasilnya adalah
perkiraan, bukan sertifikat kredit karbon.

Kalau perangkat punya kurang dari dua pembacaan OD, angka CO2 akan tampil `n/a`.

Beberapa hal yang perlu diingat saat membaca grafik:

- Garis OD yang naik bukan berarti berat kering naik dengan sendirinya. Perlu kalibrasi
  OD ke berat kering pada alat yang sama.
- Pembacaan OD di atas sekitar 1 untuk jalur cahaya 1 cm berada di luar rentang linear.
  Sampel seperti itu sebaiknya diencerkan dan diukur ulang.
- Grafik dari data simulasi menunjukkan perilaku model, bukan kinerja reaktor nyata.

Dashboard juga punya formulir forecast kecil. Isi volume, jumlah hari, dan galur
(jenis alga). Harga bersifat opsional. Kalau harga kosong, bagian uang tidak dihitung.

## 5. Arti label SIMULATED

Setiap catatan punya kolom `source`. Nilainya hanya dua:

- `simulated`: data dari model atau simulasi,
- `measured`: data dari sensor pada alat nyata.

Kolom ini wajib diisi. Data simulasi tidak boleh diberi label `measured`.

Tanda-tanda data simulasi di proyek ini:

- Dashboard menampilkan tanda merah besar **SIMULATED DATA**.
- Setiap gambar laporan punya kotak keterangan **SIMULATED DATA — not measured**.
- Ekspor CSV dan JSON tetap menyimpan kolom `source` dengan nilai `simulated`.

Saat ini semua data contoh adalah simulasi. Belum ada alat fisik yang mengirim data
`measured`. Jangan mengubah label `simulated` menjadi `measured`, termasuk saat
membagikan file. Data simulasi bukan bukti bahwa reaktor sudah bekerja di dunia nyata.

## 6. Ringkasan kalibrasi

Kalibrasi adalah kegiatan mencocokkan angka sensor dengan nilai acuan. Ada dua
kalibrasi utama dan dua pemeriksaan sensor:

| Kegiatan | Tujuannya |
| --- | --- |
| Blank (I0) | Mengukur cahaya yang lewat medium (air bernutrisi untuk alga) saja, tanpa alga. |
| OD750 ke berat kering | Membuat garis `berat kering [g/L] = slope × OD750 + intercept`. |
| Kalibrasi pH dua titik | Mengubah tegangan sensor pH menjadi nilai pH. |
| Pemeriksaan suhu | Membandingkan sensor DS18B20 dengan termometer acuan. |

### Blank

Blank adalah pembacaan detektor (sensor cahaya) melalui medium saja. Syaratnya: LED,
panjang gelombang, dan jalur cahaya harus sama dengan saat mengukur sampel. Rumusnya:

```text
OD = log10(I0 / I)
```

`I0` adalah pembacaan blank dan `I` adalah pembacaan sampel. Pembacaan nol atau negatif
ditolak. Blank bukan kalibrasi biomassa; blank hanya menetapkan titik acuan cahaya.

### OD750 ke berat kering

Hubungan OD ke berat kering berbeda untuk setiap galur dan setiap alat. Karena itu
hubungan ini harus diukur, bukan diasumsikan. Caranya adalah seri pengenceran dengan
lima tingkat atau lebih, lalu mengeringkan sampel dan menimbangnya dengan neraca
0,1 mg. Setelah itu, buat garis lurus antara OD dan berat kering.

Perangkat lunak ini membawa kalibrasi sementara:

```text
0.4 g/L per satuan OD750
```

Kalibrasi itu adalah placeholder, ditandai `is_placeholder: true`. Jangan percaya angka
biomassa atau CO2 sebelum kalibrasi diganti dengan hasil pengukuran pada alat nyata.

### pH dan suhu

Kalibrasi pH memakai dua larutan buffer (larutan dengan pH tetap), misalnya pH 4 dan
pH 7 untuk kultur netral, atau pH 7 dan pH 10 untuk Spirulina. Buffer ketiga dipakai
sebagai pemeriksaan. Sensor suhu diperiksa dengan air es dan air hangat, lalu
dibandingkan dengan termometer acuan.

Protokol lengkap ada di [calibration-protocol.md](calibration-protocol.md). Protokol itu
adalah acuan desain, bukan hasil uji. Belum ada alat fisik yang dikalibrasi.
Latar belakang metode ada di [optical-density.md](optical-density.md) dan
[co2-method.md](co2-method.md).

## 7. Kepemilikan data

Data milik orang yang menjalankan reaktor. Data disimpan di file SQLite lokal bernama
`pbr.db`. Tidak ada unggahan otomatis. File itu bisa disalin, dicadangkan, atau
dipindahkan seperti file biasa.

### Tiga tingkat berbagi

Setiap perangkat punya satu tingkat berbagi (sharing tier). Tingkat ini hanya label
lokal di database Anda. Tingkat bukan unggahan, bukan lisensi, dan bukan kontrol akses.
Perangkat baru selalu `private`.

| Tingkat | Muncul di ekspor publik? | Dihitung di agregat area? | Artinya |
| --- | --- | --- | --- |
| `private` | tidak | tidak | Bawaan. Hanya tampilan lokal dan tampilan pemilik yang memperlihatkan perangkat. |
| `cooperative` | tidak | ya, dengan kode area | Label untuk berbagi di dalam koperasi. Panennya ikut dihitung kalau kode area diisi. |
| `public` | ya | ya, dengan kode area | Pembacaan dan panennya boleh muncul di ekspor publik. Panennya ikut dihitung kalau kode area diisi. |

Ekspor publik adalah tampilan untuk orang luar: `GET /readings` dan `GET /harvests`
tanpa filter perangkat, `GET /export.csv`, dan ekspor `pbr.storage.ReadingStore` dengan
pengaturan bawaan. Catatan panen mengikuti aturan yang sama. Panen hanya ikut ekspor
publik kalau perangkatnya `public`.

Tampilan pemilik tetap memperlihatkan semua perangkat, apa pun tingkatnya:
`GET /readings?device_id=...`, `GET /harvests?device_id=...`, `GET /devices`, dashboard,
`python -m pbr report`, dan `python -m pbr harvest list`.

Karena hanya label lokal, mengubah tingkat tidak mengirim data ke mana pun. API lokal
juga tidak punya login. Siapa pun yang bisa menjangkau server bisa meminta perangkat
dengan id tertentu, apa pun tingkatnya. Jalankan server hanya di 127.0.0.1 (bawaan)
atau jaringan lokal yang dipercaya.

### Mengatur tingkat dan kode area

Gunakan `share`. Minimal salah satu dari `--tier` dan `--area-code` harus diisi.
Contoh berikut berurutan pada satu perangkat.

```bash
python -m pbr share demo-01 --tier public --db pbr.db
```

```text
device 'demo-01': sharing tier public; area_code not set; consent recorded by 'owner'
```

Tambah kode area tanpa mengubah tingkat:

```bash
python -m pbr share demo-01 --area-code ID-JB-01 --db pbr.db
```

```text
device 'demo-01': area_code ID-JB-01; sharing tier unchanged at 'public'
```

Ubah keduanya sekaligus:

```bash
python -m pbr share demo-01 --tier cooperative --area-code ID-JB-01 --db pbr.db
```

```text
device 'demo-01': sharing tier cooperative; area_code ID-JB-01; consent recorded by 'owner'
```

`--changed-by NAMA` mencatat siapa yang melakukan perubahan. Bawaannya `owner`. Nama
ini diisi sendiri, bukan verifikasi identitas.

```bash
python -m pbr share demo-01 --tier cooperative --area-code ID-JB-01 --changed-by Bu-Rina --db pbr.db
```

```text
device 'demo-01': sharing tier cooperative; area_code ID-JB-01; consent recorded by 'Bu-Rina'
```

`publish` dan `unpublish` masih bisa dipakai. Keduanya sekarang alias: `publish` sama
dengan `--tier public`, dan `unpublish` sama dengan `--tier private`. Keduanya juga
menerima `--changed-by`.

```bash
python -m pbr publish demo-01 --db pbr.db
```

```text
device 'demo-01': published; its readings can appear in public exports
```

```bash
python -m pbr unpublish demo-01 --db pbr.db
```

```text
device 'demo-01': unpublished; excluded from public exports
```

Aturan kode area:

- tulis teks bebas berupa label kasar tingkat kecamatan, misalnya `ID-JB-01`;
- jangan pernah menulis koordinat GPS atau alamat lengkap;
- panjang maksimal 64 karakter; spasi di awal dan akhir dibuang;
- kode area kosong (`--area-code ''`) menghapus kode area;
- agregat memakai kode area yang berlaku saat perintah agregat dijalankan.

Mengubah kode area saja tidak mengubah tingkat dan tidak menambah catatan persetujuan.

### Kelompok minimum dan agregat

`aggregate` menjumlahkan panen per kode area dan per periode. Hanya perangkat
`cooperative` atau `public` yang punya kode area yang dihitung. Perangkat `private` dan
perangkat tanpa kode area tidak pernah dihitung.

Untuk mencoba di `pbr.db` dari langkah 2, kembalikan `demo-01` ke tingkat
`cooperative`, tambahkan satu catatan panen simulasi, lalu jalankan agregat.
Perangkat sudah punya kode area `ID-JB-01` dari contoh di atas.

```bash
python -m pbr share demo-01 --tier cooperative --db pbr.db
python -m pbr harvest add --device demo-01 --wet-mass-g 4.1 --dry-mass-g 0.8 --method simulated_threshold --timestamp 2026-01-01T00:00:00Z --db pbr.db
python -m pbr aggregate --area ID-JB-01 --period month --db pbr.db
```

```text
area 'ID-JB-01', period month, minimum 5 devices
no group met the minimum of 5 devices
suppressed: 1 group with fewer than 5 devices
```

Satu perangkat masih di bawah batas 5, jadi kelompoknya disembunyikan. Program hanya
melaporkan jumlah kelompok yang disembunyikan, bukan totalnya.

Jika jumlah perangkat mencapai batas, keluarannya berisi satu baris per kelompok.
Contoh ilustratif untuk enam perangkat (angka dibuat-buat, bukan dari `pbr.db`):

```text
area 'ID-JB-01', period month, minimum 5 devices
2026-01: 6 devices, 6 harvests, 60 g wet, 12 g dry (6 recorded); 6 simulated, 0 measured
```

- `--period week` memakai minggu ISO: mulai Senin, kunci seperti `2026-W01`.
- `--period month` memakai bulan kalender: kunci seperti `2026-01`.
- Keduanya memakai waktu UTC.
- `--min-devices K` mengubah batas minimum. Bawaannya 5 perangkat berbeda. Nilai
  terkecil yang diterima adalah 2.
- Hasilnya hanya total kelompok. Tidak ada id perangkat dan tidak ada baris per
  perangkat.

### Catatan persetujuan

Setiap kali tingkat berbagi diatur lewat `share`, `publish`, atau `unpublish`, program
menambah satu catatan persetujuan (consent record) di database lokal. Perintah
`simulate --publish` juga menambah catatan yang sama. Catatan berisi id perangkat,
tingkat baru, waktu UTC, dan nama `changed_by`. Nama itu diisi sendiri; bawaannya
`owner`. Nama tersebut bukan verifikasi identitas dan tidak dicek ke akun mana pun.

Perubahan kode area saja tidak menambah catatan persetujuan, karena tingkatnya tidak
berubah. `withdraw` menghapus semua catatan persetujuan perangkat itu.

Lihat tingkat dan riwayat persetujuan dari Python:

```python
from pbr.storage import ReadingStore

with ReadingStore("pbr.db") as store:
    print(store.get_sharing_tier("demo-01"))  # private kalau belum ada baris
    print(store.get_area_code("demo-01"))  # None kalau belum diisi
    for consent in store.consents(device_id="demo-01"):
        print(consent.changed_at, consent.sharing_tier, consent.changed_by)
```

Contoh satu baris (waktu bisa berbeda):
`2026-12-08 16:47:53.451299+00:00 cooperative Sofyan`.

### Menarik data (withdraw)

`withdraw` menghapus data satu perangkat dari database lokal: semua pembacaan, semua
catatan panen, pengaturan berbagi (tingkat dan kode area), dan catatan persetujuannya.
Perangkat lain tidak disentuh. Tindakan ini permanen dan tidak bisa dibatalkan.

```bash
python -m pbr withdraw demo-01 --db pbr.db
```

Perintah ini bertanya dulu:

```text
device 'demo-01': delete all readings, harvests, sharing setting, and consent records? This cannot be undone. [y/N]
```

Ketik `y` lalu Enter untuk menghapus. Jawaban lain membatalkan tanpa menghapus apa pun
dan menampilkan `device 'demo-01': cancelled; nothing was deleted`. Untuk skrip atau
proses otomatis, tambahkan `--yes` supaya pertanyaan dilewati:

```bash
python -m pbr withdraw demo-01 --db pbr.db --yes
```

Setelah dihapus, program melaporkan jumlah yang dihapus, misalnya:

```text
device 'demo-01': withdrew 676 readings, 0 harvests, and its sharing and consent records
```

Angka itu bisa berbeda sesuai isi database. Salinan yang sudah diekspor, screenshot,
atau file yang sudah dikirim ke orang lain tidak bisa ditarik kembali. Buat cadangan
dulu kalau data masih mungkin dibutuhkan.

### Lisensi dan template koperasi

- Kode program: MIT.
- Desain hardware: CERN-OHL-S-2.0.
- Dokumentasi dan data bersama: CC-BY-4.0. Lihat [DATA-LICENSE.txt](DATA-LICENSE.txt).

Data setiap reaktor milik orang yang menjalankannya. Pemilik memilih apakah data itu
dibagikan. Menetapkan tingkat berbagi tidak dengan sendirinya memberikan lisensi.

Untuk koperasi, ada [template kesepakatan koperasi](data-cooperative-agreement-template.md).
Isinya contoh hal yang dibagikan anggota, manfaat yang kembali, dan cara keluar.
Dokumen itu template, bukan nasihat hukum. Sesuaikan dengan aturan setempat.

Penjelasan lengkap ada di [data-governance.md](data-governance.md).

## 8. Keselamatan

Bagian ini untuk nanti, saat reaktor fisik dibangun. Proyek ini belum punya alat fisik,
jadi tidak ada alat yang bisa diuji atau dipakai sekarang.

- **Listrik 220 V.** Pekerjaan listrik harus dilakukan oleh teknisi listrik yang
  berkualifikasi. Pasang saklar pengaman arus bocor (RCD/GFCI) 30 mA pada sirkuit yang
  memberi daya reaktor. Tekan tombol ujinya secara berkala.
- **Listrik dan air.** Jauhkan kotak elektronik dari air. Pakai lengkungan kabel
  (drip loop) supaya air menetes sebelum masuk kotak, konektor kedap air (gland), dan
  kotak tahan debu serta cipratan air (IP65 atau lebih baik) di area basah. Cabut
  listrik sebelum membersihkan, memindahkan, atau memasukkan tangan ke wadah.
- **Bahan kimia pH.** Pakai sarung tangan dan kacamata pelindung. Ikuti label bahan.
  Jangan mencampur bahan tanpa petunjuk.
- **Keamanan pangan.** Jangan makan alga dari reaktor yang belum diuji. Reaktor ini
  bukan alat pangan bersertifikat. Kebersihan wadah dan air sangat penting.
- **CO2.** Jangan memakai CO2 bertekanan tanpa pengatur tekanan (regulator) dan
  ventilasi yang benar. Ruangan tertutup dengan CO2 bocor bisa berbahaya.
- **Cahaya.** LED untuk sensor OD memancarkan cahaya inframerah dekat (750 nm). Jangan
  melihat langsung ke LED atau ke arah jalur cahayanya.

Panduan lengkap ada di [safety.md](safety.md). Daftar bagian dan perakitan ada di
[../hardware/BOM.md](../hardware/BOM.md), [../hardware/wiring.md](../hardware/wiring.md),
dan [../hardware/assembly.md](../hardware/assembly.md).

## 9. Kalau ada masalah

| Gejala | Penyebab umum dan solusi |
| --- | --- |
| `error: database pbr.db does not exist` | Database belum dibuat. Jalankan `python -m pbr simulate --device demo-01 --days 7 --db pbr.db --publish` dulu. |
| Port 8000 sudah dipakai | Hentikan program lain, atau jalankan `python -m pbr serve --port 8001` lalu buka port 8001. |
| `python: command not found` | Coba `python3` untuk membuat venv dan menjalankan perintah. |
| Grafik kosong, tabel angka terisi | Chart.js dari CDN (server penyedia file grafik) tidak termuat. Periksa internet atau pemblokir iklan. Data tetap ada di tabel. |
| Tidak ada data di `/export.csv` | Perangkat masih privat. Jalankan `python -m pbr share demo-01 --tier public --db pbr.db`. |
| Angka CO2 tampil `n/a` | Perangkat punya kurang dari dua pembacaan OD. |

Semua data yang muncul dari simulator memang simulasi. Itu bukan kesalahan, dan bukan
tanda alat sudah diuji.

## 10. Istilah

| Istilah | Arti singkat |
| --- | --- |
| PBR | Photobioreactor: wadah tertutup untuk menumbuhkan mikroalga. |
| OD750 | Optical density pada 750 nm; ukuran kekeruhan kultur (air tempat alga tumbuh). |
| PAR | Cahaya yang bisa dipakai fotosintesis, dalam µmol m⁻² s⁻¹. |
| pH | Ukuran keasaman; makin rendah makin asam. |
| CO2 terikat | Perkiraan CO2 yang diubah menjadi biomassa. |
| Simulasi | Data dari model komputer, bukan dari sensor nyata. |
| venv | Folder lingkungan Python khusus proyek. |
| API | Antarmuka alamat web untuk mengambil atau mengirim data. |
| Dashboard | Halaman web berisi grafik dan angka. |
| SQLite | Format database sederhana berupa satu file. |
| CSV | File teks berisi tabel yang bisa dibuka di spreadsheet. |
| Placeholder | Nilai sementara yang harus diganti dengan hasil pengukuran. |
| Tingkat berbagi (tier) | Label lokal perangkat: `private`, `cooperative`, atau `public`. Bukan unggahan dan bukan kontrol akses. |
| Kode area (area code) | Label kasar tingkat kecamatan, teks bebas maksimal 64 karakter; bukan GPS. |
| Agregat (aggregate) | Total kelompok per kode area dan periode; bukan baris per perangkat. |
| Catatan persetujuan (consent record) | Catatan lokal setiap penetapan tingkat: tingkat baru, waktu UTC, dan nama `changed_by`. |

## 11. Kembali ke dokumentasi lain

- [README proyek](../README.md) — gambaran umum dan cara cepat menjalankan.
- [Dashboard dan laporan](dashboard.md) — penjelasan grafik dan gambar PNG.
- [Format data](data-schema.md) — arti delapan kolom pada setiap catatan.
- [Kepemilikan data](data-governance.md) — tiga tingkat berbagi, kode area, agregat, catatan persetujuan, withdraw.
- [Template kesepakatan koperasi](data-cooperative-agreement-template.md) — contoh kesepakatan anggota; template, bukan nasihat hukum.
- [Kalibrasi](calibration-protocol.md) — protokol blank, OD ke berat kering, pH, suhu.
- [Keselamatan](safety.md) — listrik, air, bahan kimia, pangan, CO2.
- [Metode CO2](co2-method.md) — asumsi dan batas perkiraan CO2.

Kalau panduan ini berbeda dengan perilaku program, program dan tes di repositori adalah
acuan. Panduan ini hanya menjelaskan cara memakainya.