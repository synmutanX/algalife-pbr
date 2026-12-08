# Data cooperative agreement template

**What this is:** a fill-in template for a small data cooperative of reactor owners. It records what members share, what they get back, and how they can leave.
**Who it is for:** the coordinator and members of a small data cooperative, and anyone helping them write the agreement down.

**Template, not legal advice.** This is a starting point for your group to fill in and adapt. It is not a substitute for advice from someone who knows local law.

**Apa ini:** templat yang diisi sendiri untuk koperasi data kecil yang anggotanya pemilik reaktor. Templat ini mencatat apa yang dibagikan anggota, apa yang mereka terima kembali, dan bagaimana mereka dapat keluar.
**Untuk siapa:** koordinator dan anggota koperasi data kecil, serta siapa pun yang membantu mereka menuliskan kesepakatan ini.

**Templat, bukan nasihat hukum.** Ini titik awal untuk diisi dan disesuaikan oleh kelompok Anda. Ini bukan pengganti nasihat dari orang yang memahami hukum setempat.

## English version

### 1. Purpose and parties

This agreement is made by the members of the data cooperative named below. Its purpose is to record, in plain language, what data members share, what the cooperative gives back, and how a member can leave.

Fill in the blanks:

- Cooperative name: ______________________________
- Area code used by the cooperative: ______________________________
  (a coarse district label such as `ID-JB-01`; never GPS coordinates or a precise address)
- Coordinator name and contact: ______________________________
- Date this version was agreed: ______________________________

The parties are the members of the cooperative named above. The coordinator named above is the contact for the cooperative. A member is a person who runs one or more reactors and chooses to join. Each member keeps ownership of the data from their own reactor.

### 2. What members share

Each device has one sharing tier. The tier applies to that device's readings and harvest records.

| Tier | What it means for this device |
| --- | --- |
| `private` | The default. Excluded from public exports and from area group totals. The device stays visible in local and owner views. |
| `cooperative` | Excluded from public exports. Its harvests are counted in area group totals when the device has an area code. |
| `public` | Its readings and harvests may appear in public exports. Its harvests are counted in area group totals when the device has an area code. |

A device is `private` when it first appears. A member chooses another tier explicitly. A member with several devices can choose a different tier for each device.

Each device may have one coarse `area_code`: a district-level label of at most 64 characters, for example `ID-JB-01`. It is not a location. Never put GPS coordinates or a precise address in it. The area code is needed for the device's harvests to be counted in area group totals.

Every time the tier is set with the software, a consent record is appended to the local database, even when the tier is set to its current value. The record holds the new tier, the UTC time of the change, and a self-declared name (the default is `owner`). The name is not checked against an account and is not authentication. The record is a local history entry, not a signature. A change to only the area code does not append a consent record.

A tier is a local label. Choosing a tier does not upload data, and the software does not upload anything by itself. Transferring data to another person or server is a separate, explicit step that the member decides and performs. Only set a device to `public` if the member has the right to publish its data.

### 3. What members get back

The cooperative prepares group totals for one area code in one period: one ISO week (Monday to Sunday) or one calendar month, in UTC. A group is one area code in one period. Group totals are built from harvest records, not readings.

Only `cooperative` and `public` devices with an area code are counted. `private` devices and devices without an area code are not counted.

A group total is shown only when at least the agreed minimum number of distinct devices harvested in that area and period. The default minimum is 5, and the group may agree a different minimum, but never below 2. Agreed minimum for this cooperative: ______ distinct devices (leave blank to use 5). Groups below the minimum are suppressed: their totals are not shown.

The group view returns totals only. It reports things like the number of devices, the number of harvests, wet mass, dry mass when recorded, and how many harvests were simulated or measured. It never returns per-device rows or device ids.

Harvest forecasts are illustrative simulated baselines until the group has measured harvest data. They are estimates, not evidence of real-world accuracy.

Nothing in this agreement or the software promises money, yield, carbon credits, or market access.

A member can still read their own per-device data locally. Group totals do not replace a member's own records.

### 4. Data licence and ownership

Each member owns the data from their own reactor. This agreement does not transfer ownership.

The project releases its documentation and demo data under Creative Commons Attribution 4.0 International (CC-BY-4.0). The licence text is in [DATA-LICENSE.txt](DATA-LICENSE.txt) (`docs/DATA-LICENSE.txt`). Data from a member's reactor is not automatically under that licence.

The group may record the licence it uses for shared member data here: ______________________________

Setting a tier alone does not grant a licence. The owner decides whether their data is licensed, and under what terms, separately from the tier.

Simulated records stay labelled `simulated` in exports. Do not relabel simulated records as measured. In this project, no physical reactor has been built or tested, so every example and demo record is simulated.

### 5. Leaving and withdrawing

A member can leave the cooperative. Leaving does not require deleting data: a member can leave and keep their local database as it is. Leaving the cooperative does not automatically change a device's tier. To stop sharing a device, set its tier back to `private`.

```bash
python -m pbr share demo-01 --tier private
```

Replace `demo-01` with the device id. Run it in a folder that already has `pbr.db`, for example after the quickstart. If the database is not the default `pbr.db`, add `--db PATH`. The command reports the new tier and appends a consent record. For a device with no area code it prints:

```text
device 'demo-01': sharing tier private; area_code not set; consent recorded by 'owner'
```

To delete a device's data locally, the member may also run:

```bash
python -m pbr withdraw demo-01 --yes
```

This deletes that device's readings, harvest records, sharing setting (tier and area code), and consent records in one local transaction. Other devices are not touched. Use the same device id as above. Without `--yes`, the command asks for confirmation first; answer `y` to delete.

The deletion is permanent locally and cannot be undone. Withdrawing cannot recall copies that were already exported or sent, and cannot recall group totals that were already shared or exported. Export a copy before withdrawing if the member wants to keep one.

Withdrawing a device means it is no longer counted in future area group totals. The counts in the withdrawal message depend on the device's data; for example, the command can print:

```text
device 'demo-01': withdrew 100 readings, 0 harvests, and its sharing and consent records
```

### 6. Limits, changes, and disputes

How the group changes this agreement: ______________________________

Contact for questions or disputes: ______________________________

The local API has no authentication and no login. Anyone who can reach it can ask for a device by id, whatever its tier. Keep the API on `127.0.0.1` (the default) or a trusted local network. Do not expose it to the public internet.

This agreement is not a certification and is not a carbon-credit contract. It does not certify any reactor, data set, or cooperative.

### 7. Signatures and acknowledgement

Optional. Each member who joins may complete one row. Keep the completed agreement with the cooperative's records.

| Member name | Device id(s) | Date | Chosen tier for each device (private / cooperative / public) | Signature (optional) |
| --- | --- | --- | --- | --- |
|  |  |  |  |  |
|  |  |  |  |  |
|  |  |  |  |  |

Signing or acknowledging this agreement does not upload data and does not by itself grant a licence.

---

**Template only, not legal advice.** Check local law before using this agreement. The software behaviour described here is the behaviour of the current version of AlgaLife PBR.

## Versi Bahasa Indonesia

### 1. Tujuan dan pihak

Kesepakatan ini dibuat oleh anggota koperasi data yang namanya diisi di bawah. Tujuannya adalah mencatat, dengan bahasa sederhana, data apa yang dibagikan anggota, apa yang diberikan koperasi kembali, dan bagaimana seorang anggota dapat keluar.

Isi bagian kosong:

- Nama koperasi: ______________________________
- Kode area yang dipakai koperasi: ______________________________
  (label kasar tingkat kecamatan/kabupaten seperti `ID-JB-01`; jangan pernah memakai koordinat GPS atau alamat lengkap)
- Nama dan kontak koordinator: ______________________________
- Tanggal versi ini disepakati: ______________________________

Pihak dalam kesepakatan ini adalah anggota koperasi yang namanya diisi di atas. Koordinator yang namanya diisi di atas adalah kontak koperasi. Anggota adalah orang yang menjalankan satu atau lebih reaktor dan memilih untuk bergabung. Setiap anggota tetap menjadi pemilik data dari reaktornya sendiri.

### 2. Apa yang dibagikan anggota

Setiap perangkat memiliki satu tingkat berbagi (sharing tier). Tingkat ini berlaku untuk pembacaan dan catatan panen perangkat tersebut.

| Tingkat | Artinya untuk perangkat ini |
| --- | --- |
| `private` | Bawaan. Tidak masuk ekspor publik dan tidak masuk total kelompok area. Perangkat tetap terlihat di tampilan lokal dan tampilan pemilik. |
| `cooperative` | Tidak masuk ekspor publik. Catatan panennya dihitung dalam total kelompok area jika perangkat punya kode area. |
| `public` | Pembacaan dan catatan panennya dapat muncul di ekspor publik. Catatan panennya dihitung dalam total kelompok area jika perangkat punya kode area. |

Perangkat berstatus `private` saat pertama muncul. Anggota memilih tingkat lain secara eksplisit. Anggota yang punya beberapa perangkat dapat memilih tingkat berbeda untuk setiap perangkat.

Setiap perangkat dapat memiliki satu `area_code` (kode area) yang kasar: label tingkat kecamatan/kabupaten dengan panjang paling banyak 64 karakter, misalnya `ID-JB-01`. Ini bukan lokasi. Jangan pernah menaruh koordinat GPS atau alamat lengkap di dalamnya. Kode area diperlukan agar catatan panen perangkat dihitung dalam total kelompok area.

Setiap kali tingkat diatur lewat perangkat lunak, satu catatan persetujuan ditambahkan ke basis data lokal, termasuk saat tingkat diatur ke nilai yang sama. Catatan itu berisi tingkat baru, waktu perubahan dalam UTC, dan nama yang diisi sendiri (bawaannya `owner`). Nama itu tidak diperiksa terhadap akun dan bukan autentikasi. Catatan itu adalah riwayat lokal, bukan tanda tangan. Perubahan hanya pada kode area tidak menambahkan catatan persetujuan.

Tingkat berbagi adalah label lokal. Memilih tingkat tidak mengunggah data, dan perangkat lunak tidak mengunggah apa pun dengan sendirinya. Memindahkan data ke orang atau server lain adalah langkah terpisah yang eksplisit, yang diputuskan dan dilakukan oleh anggota. Atur perangkat ke tingkat `public` hanya jika anggota berhak mempublikasikan datanya.

### 3. Apa yang diterima anggota kembali

Koperasi menyiapkan total kelompok untuk satu kode area dalam satu periode: satu minggu ISO (Senin sampai Minggu) atau satu bulan kalender, dalam UTC. Satu kelompok adalah satu kode area dalam satu periode. Total kelompok dihitung dari catatan panen, bukan dari pembacaan.

Hanya perangkat `cooperative` dan `public` dengan kode area yang dihitung. Perangkat `private` dan perangkat tanpa kode area tidak dihitung.

Total kelompok ditampilkan hanya jika jumlah perangkat berbeda dengan sedikitnya satu panen di area dan periode itu mencapai batas minimum yang disepakati. Batas bawaannya 5, dan kelompok dapat menyepakati batas lain, tetapi tidak boleh di bawah 2. Batas minimum untuk koperasi ini: ______ perangkat berbeda (biarkan kosong untuk memakai 5). Kelompok yang lebih kecil dari batas tidak ditampilkan: totalnya tidak dikembalikan.

Tampilan kelompok hanya mengembalikan total. Tampilan itu melaporkan hal-hal seperti jumlah perangkat, jumlah panen, massa basah, massa kering bila tercatat, dan berapa panen yang bersifat simulasi dan berapa yang terukur. Tampilan itu tidak pernah mengembalikan baris per perangkat atau id perangkat.

Prakiraan panen adalah patokan simulasi yang bersifat ilustratif sampai kelompok punya data panen terukur. Prakiraan itu adalah perkiraan, bukan bukti ketepatan di dunia nyata.

Tidak ada bagian dalam kesepakatan ini atau dalam perangkat lunak yang menjanjikan uang, hasil panen, kredit karbon, atau akses pasar.

Anggota tetap dapat membaca data perangkatnya sendiri secara lokal. Total kelompok tidak menggantikan catatan milik anggota.

### 4. Lisensi dan kepemilikan data

Setiap anggota memiliki data dari reaktornya sendiri. Kesepakatan ini tidak memindahkan kepemilikan.

Proyek ini merilis dokumentasi dan data demo di bawah Creative Commons Attribution 4.0 International (CC-BY-4.0). Teks lisensinya ada di [DATA-LICENSE.txt](DATA-LICENSE.txt) (`docs/DATA-LICENSE.txt`). Data dari reaktor anggota tidak otomatis memakai lisensi itu.

Kelompok dapat mencatat lisensi yang dipakai untuk data anggota yang dibagikan di sini: ______________________________

Menetapkan tingkat berbagi saja tidak memberikan lisensi. Pemilik memutuskan apakah datanya dilisensikan dan dengan syarat apa, terpisah dari tingkat berbagi.

Catatan simulasi tetap diberi label `simulated` di ekspor. Jangan mengubah label catatan simulasi menjadi terukur. Di proyek ini belum ada reaktor fisik yang dibangun atau diuji, jadi semua catatan contoh dan demo adalah simulasi.

### 5. Keluar dan menarik data

Anggota dapat keluar dari koperasi. Keluar tidak mengharuskan penghapusan data: anggota dapat keluar dan menyimpan basis data lokalnya apa adanya. Keluar dari koperasi tidak otomatis mengubah tingkat perangkat. Untuk berhenti membagikan sebuah perangkat, kembalikan tingkatnya ke `private`.

```bash
python -m pbr share demo-01 --tier private
```

Ganti `demo-01` dengan id perangkat. Jalankan di folder yang sudah punya `pbr.db`, misalnya setelah quickstart. Jika basis data bukan `pbr.db` bawaan, tambahkan `--db PATH`. Perintah ini melaporkan tingkat baru dan menambahkan catatan persetujuan. Untuk perangkat tanpa kode area, keluarannya:

```text
device 'demo-01': sharing tier private; area_code not set; consent recorded by 'owner'
```

Untuk menghapus data perangkat itu secara lokal, anggota juga dapat menjalankan:

```bash
python -m pbr withdraw demo-01 --yes
```

Perintah ini menghapus pembacaan, catatan panen, pengaturan berbagi (tingkat dan kode area), dan catatan persetujuan perangkat itu dalam satu transaksi lokal. Perangkat lain tidak disentuh. Tanpa `--yes`, perintah ini meminta konfirmasi lebih dulu; jawab `y` untuk menghapus.

Penghapusan bersifat permanen secara lokal dan tidak dapat dibatalkan. Penarikan tidak dapat menarik kembali salinan yang sudah diekspor atau dikirim, dan tidak dapat menarik kembali total kelompok yang sudah dibagikan atau diekspor. Ekspor salinan sebelum menarik data jika anggota ingin menyimpannya.

Perangkat yang ditarik tidak lagi dihitung dalam total kelompok area berikutnya. Jumlah dalam pesan penarikan bergantung pada data perangkat; misalnya, perintah dapat menampilkan:

```text
device 'demo-01': withdrew 100 readings, 0 harvests, and its sharing and consent records
```

### 6. Batasan, perubahan, dan perselisihan

Cara kelompok mengubah kesepakatan ini: ______________________________

Kontak untuk pertanyaan atau perselisihan: ______________________________

API lokal tidak memiliki autentikasi dan tidak punya login. Siapa pun yang dapat menjangkaunya dapat meminta perangkat berdasarkan id, apa pun tingkatnya. Jalankan API di `127.0.0.1` (bawaan) atau jaringan lokal yang dipercaya. Jangan membukanya ke internet publik.

Kesepakatan ini bukan sertifikasi dan bukan kontrak kredit karbon. Kesepakatan ini tidak memberikan sertifikat untuk reaktor, kumpulan data, atau koperasi.

### 7. Tanda tangan dan pernyataan

Opsional. Setiap anggota yang bergabung dapat mengisi satu baris. Simpan kesepakatan yang sudah diisi bersama catatan koperasi.

| Nama anggota | ID perangkat | Tanggal | Tingkat yang dipilih untuk setiap perangkat (private / cooperative / public) | Tanda tangan (opsional) |
| --- | --- | --- | --- | --- |
|  |  |  |  |  |
|  |  |  |  |  |
|  |  |  |  |  |

Menandatangani atau menyatakan setuju pada kesepakatan ini tidak mengunggah data dan tidak dengan sendirinya memberikan lisensi.

---

**Templat, bukan nasihat hukum.** Periksa hukum setempat sebelum memakai kesepakatan ini. Perilaku perangkat lunak yang dijelaskan di sini adalah perilaku versi AlgaLife PBR saat ini.
