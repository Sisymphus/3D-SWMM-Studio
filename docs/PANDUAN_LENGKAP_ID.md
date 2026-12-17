
# SWMM Studio: Panduan Lengkap Semua Tool dan Fungsi

Panduan ini membahas **setiap tombol ribbon, setiap item menu klasik, setiap perintah CAD, setiap tab, panel, dan dialog** di SWMM Studio. Isinya dibuat dari daftar tombol yang benar-benar ada di aplikasi; skrip pembuat panduan ini punya pengecekan otomatis yang gagal kalau ada tombol atau menu tanpa penjelasan.

**SWMM Studio** adalah aplikasi desktop untuk mendesain dan menganalisis jaringan saluran drainase. Mesin hitungnya **EPA SWMM 5.2.4** (dipanggil lewat ctypes), antarmukanya PySide6 dengan ribbon bergaya Revit.

## Alur kerja singkat

1. **Siapkan model**: gambar langsung di peta 2D, atau impor DXF (Insert > CAD (DXF)), atau buka .inp yang sudah ada.
2. **Atur dasar**: Drainage > Defaults (penampang awal), Drainage > Rainfall (hujan), Analyze > Options (opsi simulasi).
3. **Hubungkan catchment ke saluran** (Link catchment atau Catchment outlets).
4. **Jalankan** simulasi (F5 atau F9).
5. **Baca hasil**: warna peta, panel Problems, tabel, grafik, 3D, animasi.
6. **Perbaiki desain**: Auto-design, Precast auto-size, edit manual, lalu jalankan lagi.
7. **Keluarkan hasil**: DXF berskala, jadwal CSV, IFC/STEP, kuantitas beton, profil, PDF.

## Satuan

Panjang dan elevasi dalam meter, debit dalam m³/s (satuan debit default CMS), luas catchment dalam hektar, kedalaman hujan dalam mm, intensitas dalam mm/jam. Satuan debit bisa diganti di Analyze > Options, tetapi seluruh antarmuka dan ekspor disusun untuk metrik.


# 1. Tata letak layar dan navigasi

## 1.1 Bagian-bagian jendela

- **Ribbon** di atas, 10 tab: Modify, Drainage, Draw, Insert, Analyze, Animate, 3D, BIM, View, Manage. Klik dua kali nama tab untuk melipat atau membuka ribbon. Tiap tombol punya tooltip dengan shortcut dalam kurung siku.
- **Menu klasik** (File, Edit, View, Project, Report, Tools, Window, Help) mengikuti susunan EPA SWMM 5.2. Bisa disembunyikan lewat View > Classic menus.
- **Project Browser** (dock kiri): pohon Views (2D Network, Road & Section, Results, Report, Model check), Schedules (Node schedule, Channel schedule), lalu daftar Junctions, Channels, dan objek lain. Klik objek untuk memilihnya.
- **Area tab tengah**: 2D Network, Node, Link, Results, Report (.rpt), Road & Section, Model check, 3D View, Drawing.
- **Properties** (dock kanan): isi mengikuti objek terpilih (lihat bagian 4.9).
- **Problems** (dock bawah): daftar banjir, kapasitas, dan benturan ROW.
- **Animation** (dock bawah): pemutar hasil simulasi.
- **Status bar**: pesan, koordinat kursor, dan tombol-tombol pengaturan (Auto-Length, satuan debit CMS, Offsets: Depth).

## 1.2 Mouse dan keyboard di peta 2D

| Aksi | Fungsi |
|---|---|
| Roda mouse | Zoom di sekitar kursor |
| Drag (alat Select atau Pan) | Geser peta |
| Klik dua kali di area kosong | Fit ke seluruh model |
| F3 | Snap ke objek nyala/mati |
| Ctrl+klik | Salin koordinat titik yang diklik |
| Enter | Selesaikan gambar (polygon catchment, centerline jalan) |
| Klik kanan | Selesaikan gambar atau batalkan pengukuran |
| Esc | Batalkan gambar dan ukur yang berjalan, kembali ke Select |
| Delete | Hapus objek terpilih |
| Ctrl+Z / Ctrl+Y / Ctrl+Shift+Z | Undo / Redo / Redo alternatif |
| F2 | Edit properti objek terpilih |
| F1 | Buka berkas bantuan |
| F5 atau F9 | Jalankan simulasi |
| F6 | Play/Pause animasi |
| F11 | Mode fokus kanvas |

## 1.3 Sistem shortcut

- **Satu huruf** dan **Shift+huruf** berlaku di tab **2D Network** saja (misalnya J = Junction, L = Channel, Shift+A = Auto-design).
- **Ctrl+Shift+...** dan **Ctrl+Alt+...** berlaku di semua tab kecuali Drawing.
- Tombol yang kuncinya diberikan otomatis bisa berubah kalau tombol baru ditambahkan. **Selalu rujuk tooltip**, bukan hafalan lama.
- **Command palette**: Ctrl+Shift+P atau Ctrl+/ membuka kotak pencarian semua perintah ribbon; ketik sebagian nama lalu Enter.


# 2. Ribbon: semua tab, panel, dan tombol

Setiap tombol ditulis dengan nama persis di aplikasi. Kolom Shortcut diambil langsung dari tooltip tombol; kosong berarti tidak ada shortcut.


## 2.1 Tab Modify


### Panel Select

| Tombol | Shortcut | Fungsi |
|---|---|---|
| Select | S | Alat pilih (default). Klik node, saluran, atau titik/poligon catchment untuk memilihnya; panel Properties langsung menampilkan datanya. Klik dua kali = buka dialog edit. Esc dari alat lain kembali ke sini. |
| Region | G | Seleksi kotak: drag persegi di peta, semua node dan saluran di dalamnya terpilih (dipakai bersama Group edit / Group delete). |
| Pan | H | Geser tampilan peta dengan drag, tanpa mengedit apa pun. |

### Panel Modify

| Tombol | Shortcut | Fungsi |
|---|---|---|
| Properties | P | Buka properti objek terpilih (node atau saluran) di dialog edit. |
| Move | M | Pindahkan node: klik node, lalu klik lokasi barunya. Bila Auto-Length menyala (tombol di status bar), panjang saluran yang menyentuh node ikut dihitung ulang dari koordinat. |
| Delete | X | Alat hapus. Klik node (node + semua saluran yang menyentuhnya ikut terhapus, catchment yang outletnya node itu dilaporkan kehilangan outlet), klik saluran, klik catchment (titik hijau atau di dalam poligonnya), atau klik strip jalan (road beserta strip ROW-nya, ada konfirmasi). Hapus node, saluran, dan catchment bisa di-Undo (Ctrl+Z). Hapus road tidak masuk Undo karena data jalan (.road.json) terpisah dari model .inp; simpan dulu bila ragu. |
| Reverse | V | Balik arah saluran terpilih (hulu menjadi hilir). |
| Orient downhill | Shift+W | Balik semua saluran yang dasarnya menanjak terhadap arah alirannya, sehingga semuanya mengalir turun menurut elevasi dasar. Jumlah saluran yang dibalik ditampilkan di status bar. |
| Connect beds | Shift+B | Setel offset hulu/hilir semua saluran ke 0, jadi dasar saluran sama dengan invert junction di kedua ujungnya. |

### Panel Group

| Tombol | Shortcut | Fungsi |
|---|---|---|
| Select all | Shift+L | Pilih semua node dan semua saluran. |
| Group edit | Shift+E | Dialog ubah banyak objek sekaligus: pilih Selected objects atau All objects, lalu centang parameter yang mau diubah (Shape, Height/diameter, Bottom width, Side slope H:V, Manning n, Upstream offset, Downstream offset, Shift invert by ± m, Max depth) dan isi nilainya. Hanya yang dicentang yang berubah. |
| Group delete | Shift+X | Hapus semua node dan saluran yang sedang terpilih (ada konfirmasi berisi jumlahnya). Bisa di-Undo. |

### Panel History

| Tombol | Shortcut | Fungsi |
|---|---|---|
| Undo |  | Batalkan edit terakhir (Ctrl+Z). Riwayat edit disimpan sebagai tumpukan snapshot model. |
| Redo |  | Ulangi edit yang dibatalkan (Ctrl+Y atau Ctrl+Shift+Z). |
| History |  | Daftar riwayat edit. Klik satu entri = Undo sampai titik itu. |
| Copy map |  | Salin gambar peta 2D yang sedang tampil ke clipboard. |

## 2.2 Tab Drainage


### Panel Nodes

| Tombol | Shortcut | Fungsi |
|---|---|---|
| Junction | J | Alat tambah junction (manhole / bak): klik di peta. Nilai awal (max depth, invert dari kemiringan dasar otomatis) diambil dari Defaults. |
| Outfall | O | Alat tambah outfall (titik buang): klik di peta. Outfall dipakai sebagai titik kunci elevasi pada Design inverts. |
| Reservoir | R | Alat tambah reservoir (storage node): klik di peta; dasar, kedalaman maks, dan luas permukaan awal dari Defaults, bisa diubah di properti node. |

### Panel Conveyance

| Tombol | Shortcut | Fungsi |
|---|---|---|
| Channel | L | Gambar saluran: klik node awal, lalu klik node/titik akhir; klik di ruang kosong membuat node baru. Terus klik untuk menyambung saluran berikutnya; Enter atau klik kanan selesai, Esc membatalkan. Penampang dan n dari Defaults. |

### Panel Road

| Tombol | Shortcut | Fungsi |
|---|---|---|
| Road centreline | Ctrl+Alt+Shift+R | Gambar as jalan langsung di peta 2D: klik titik-titik centerline, Enter atau klik kanan untuk selesai (minimal 2 titik). Lalu muncul form lebar: median, jalan (aspal), kanstin, trotoar, taman, strip saluran, dan utility/slope, masing-masing kiri dan kanan boleh berbeda (0 = tidak ada), plus elevasi as di awal dan akhir. Jalan langsung tergambar sebesar ROW-nya dan punya section sendiri bernama '&lt;nama jalan&gt; ROW'. |
| Edit road widths | Ctrl+Alt+Shift+E | Pilih satu jalan, lalu ubah lebar tiap strip (median, jalan, kanstin, trotoar, taman, saluran, utility; kiri dan kanan terpisah, 0 = hapus strip itu). Menghapus utility dari satu jalan = isi 0 pada baris utility. Seluruh panjang jalan memakai section hasil edit. |
| Delete road | Ctrl+Alt+Shift+D | Pilih satu jalan dari daftar lalu hapus (dengan konfirmasi). Placement saluran yang menunjuk ke jalan itu dilepas; saluran di model tidak ikut terhapus. Alternatif: alat Delete lalu klik strip jalan. |

### Panel Catchment

| Tombol | Shortcut | Fungsi |
|---|---|---|
| Catchment | C | Gambar catchment (subcatchment): klik sudut-sudut poligon (minimal 3), Enter atau klik kanan untuk selesai. Dialog menanyakan outlet node (default node terdekat), % impervious, dan slope; luas (ha) dihitung dari poligon. |
| Link catchment | K | Klik catchment, lalu klik node atau titik di saluran tempat air catchment itu masuk jaringan (tanpa dialog). Shift+klik = tambah arah kedua, debit dibagi rata. |
| Split catchment | Shift+S | Potong poligon catchment: klik titik A lalu titik B sebagai garis potong (garis diperpanjang menembus poligon). Hasilnya dua catchment. |
| Divide into N… | Shift+D | Bagi satu catchment menjadi N bagian dengan luas sama. |
| Split flow… | Shift+K | Dialog titik buang catchment: pilih beberapa tujuan (node atau titik di saluran dengan station) dan persentase tiap arah; total dinormalkan ke 100%. Ada tombol 'Split 50/50 to both ends of the nearest channel'. Bisa juga dengan klik dua kali titik hijau catchment di peta. |

### Panel Structures (manual)

| Tombol | Shortcut | Fungsi |
|---|---|---|
| Control box | B | Tambah bak kontrol pada sebuah node, atau pada saluran di station tertentu (ukuran dan volume beton dihitung sebagai komponen desain). |
| Drop | D | Terjunan (drop structure) di ujung hilir sebuah saluran. |
| Stepped channel | T | Saluran tangga: n anak tangga dengan tinggi riser tertentu. |
| Culvert | U | Gorong-gorong dengan headwall. |
| Inlet / grating | I | Inlet jalan dengan grating pada sebuah node. |
| Manage components | Shift+M | Manajer komponen desain (bak kontrol, terjunan, tangga, gorong-gorong, inlet): daftar semua komponen, tambah (Add), ubah (Edit), hapus (Delete), Auto-design, dan ekspor CSV. Tabel menampilkan ID, tipe, di mana dipasang, station, deskripsi, serta volume beton, lean concrete, galian, urugan, dan bekisting tiap komponen beserta totalnya. |

### Panel Outlets & reservoir

| Tombol | Shortcut | Fungsi |
|---|---|---|
| Catchment outlets | Shift+O | Buat junction pengumpul 'CO_&lt;catchment&gt;' tepat di saluran terdekat untuk tiap catchment (tanpa saluran tambahan). Ada batas jarak maksimum catchment ke saluran (0 = tanpa batas). Tabel menunjukkan catchment, node outlet, tipe outlet, dan luas (ha). |
| Outlet to reservoir | Shift+J | Tandai junction terpilih sebagai pintu masuk ke reservoir (segitiga cyan). |
| Ordinary outlet | Shift+Y | Tandai node terpilih sebagai outlet biasa (outfall). |
| Reservoir rain | Shift+R | Tambahkan hujan yang jatuh di permukaan reservoir (SWMM tidak menghitungnya kecuali ada subcatchment hujan-permukaan). |
| Reservoir report | Shift+V | Neraca air tiap reservoir dari run terakhir (volume, inflow, outflow); bisa disimpan sebagai CSV. |

### Panel Automatic design

| Tombol | Shortcut | Fungsi |
|---|---|---|
| Auto- design | Shift+A | Desain otomatis jaringan: sambung ujung buntu, perbaiki kemiringan datar, ukur penampang, lalu tambahkan terjunan/tangga/bak kontrol. Parameter: kemiringan minimum, kemiringan maksimum saluran (lebih curam = terjunan/tangga), terjunan tunggal sampai (m), riser maks per tangga, jarak maks bak kontrol, radius sambung ujung buntu, rasio isi maks (d/D), kecepatan maks. Hasilnya menjadi komponen yang bisa diedit atau dihapus. |
| Auto-build from CAD | Shift+H | Impor DXF langsung jadi jaringan: node, saluran, dan catchment dibangun otomatis (sama dengan Insert &gt; CAD (DXF)). |
| Renumber junctions | Shift+N | Rapikan penomoran junction: J1, J2, ... dari outfall ke hulu; RI_n untuk masuk reservoir, RO_n untuk keluar. Ground dan komponen desain ikut diganti namanya. |
| Design inverts | Shift+I | Desain ulang semua invert dari outfall ke hulu (outfall dikunci) dengan kemiringan 0,2 sampai 0,3% mengikuti tanah. |
| Precast auto-size | Shift+P | Pilih unit precast (U80 sampai U300, paralel bila perlu, jumlah paling sedikit dengan Q/Qfull &lt;= 0,99) dari debit puncak run terakhir; tinggi dinding mengikuti top. |

### Panel Settings

| Tombol | Shortcut | Fungsi |
|---|---|---|
| Defaults | Shift+F | Nilai awal untuk objek baru: bentuk penampang saluran, tinggi/diameter, lebar dasar, n Manning, max depth junction, kemiringan dasar untuk invert otomatis, kedalaman dan luas reservoir. |
| Rainfall | Shift+G | Hujan rencana intensitas konstan: isi intensitas (mm/jam) dan durasi (menit); total hujan (mm) dihitung dan ditulis ke model. |

## 2.3 Tab Draw


### Panel Draw

| Tombol | Perintah | Fungsi |
|---|---|---|
| Line | `LINE` | Gambar garis lurus: klik titik pertama, lalu titik-titik berikutnya (tiap segmen satu LINE). Enter atau Esc mengakhiri; tersedia opsi Undo dan Close seperti AutoCAD. |
| Polyline | `PLINE` | Polyline (LWPOLYLINE): titik awal, lalu segmen lurus. Opsi Arc (segmen busur), Close, Halfwidth/Width (lebar awal dan akhir), Length, Undo. |
| Circle | `CIRCLE` | Lingkaran: pusat + radius (atau Diameter), 2P (dua ujung diameter), 3P (tiga titik), Ttr (dua singgung + radius). |
| Arc | `ARC` | Busur dengan beberapa cara: 3 titik, start-center-end, start-center-angle, start-center-length of chord, start-end-angle, start-end-radius, start-end-direction (arah singgung), dan kelanjutan dari objek sebelumnya. |
| Rectangle | `RECTANG` | Persegi panjang dari dua sudut berlawanan. Opsi Chamfer, Fillet, Width (tebal garis), dan Dimensions (panjang dan lebar). |
| Polygon | `POLYGON` | Poligon beraturan: jumlah sisi, lalu titik tengah dengan opsi Inscribed in circle / Circumscribed about circle + radius, atau Edge (dua titik ujung sisi). |
| Ellipse | `ELLIPSE` | Elips: titik ujung sumbu pertama, titik ujung sumbu kedua, lalu jarak ke sumbu lain; atau berbasis titik pusat. |
| Spline | `SPLINE` | Spline: klik titik-titik kontrol/lewatan; Enter menutup input. |
| Hatch | `HATCH` | Arsiran: klik titik di dalam area (Pick internal point), atau Select objects, atau seTtings untuk pola/skala/sudut. Mendukung pola solid dan gradient. |
| Boundary | `BOUNDARY` | Buat polyline tertutup dari area yang dibatasi objek: klik titik di dalam area (Advanced options tersedia). |
| Construction line | `XLINE` | Garis konstruksi tak hingga. Opsi: titik lewat, sudut (derajat), bisector (titik sudut + titik awal + titik akhir sudut), offset (jarak + pilih garis + sisi), horizontal/vertikal. |
| Ray | `RAY` | Garis semi-tak-hingga: titik awal lalu titik yang dilewati. |
| Point | `POINT` | Titik (POINT) tunggal pada lokasi yang diklik. |
| Donut | `DONUT` | Donat: diameter dalam, diameter luar, lalu klik pusat (bisa berulang); diameter dalam 0 = lingkaran terisi. |
| Divide | `DIVIDE` | Pasang titik penanda pembagi sama panjang pada objek terpilih: pilih objek lalu jumlah segmen. |
| Measure | `MEASURE` | Pasang titik penanda pada interval panjang tetap sepanjang objek: pilih objek lalu panjang segmen. |
| Make block | `BLOCK` | Buat block dari objek terpilih: nama block, titik dasar penyisipan, lalu pilih objek (objek asli diganti satu insert block). |
| Insert block | `INSERT` | Sisipkan block: pilih nama block, titik penyisipan atau opsi Scale / Rotate, lalu faktor skala dan sudut rotasi. |

### Panel Modify

| Tombol | Perintah | Fungsi |
|---|---|---|
| Move | `MOVE` | Pindahkan objek terpilih: titik dasar lalu titik tujuan, atau opsi Displacement (masukkan vektor). |
| Copy | `COPY` | Salin objek terpilih: titik dasar lalu titik kedua (bisa berulang), opsi Displacement, Array (salin berderet), Exit, Undo. |
| Erase | `ERASE` | Hapus objek terpilih. Setara tombol Delete di kanvas CAD. |
| Rotate | `ROTATE` | Putar objek terpilih: titik dasar, lalu sudut. Opsi Copy (putar salinan) dan Reference (sudut acuan lama lalu sudut baru). |
| Mirror | `MIRROR` | Cerminkan objek terpilih: dua titik garis cermin, lalu pilih hapus atau pertahankan objek asli. |
| Scale | `SCALE` | Ubah skala objek terpilih: titik dasar, lalu faktor skala. Opsi Copy dan Reference (panjang acuan lama lalu panjang baru). |
| Trim | `TRIM` | Potong objek pada tepi pemotong: pilih tepi pemotong (Enter = semua objek), lalu klik bagian yang dipotong; Shift+klik memperpanjang. |
| Extend | `EXTEND` | Perpanjang objek sampai tepi batas: pilih batas (Enter = semua), lalu klik objek; Shift+klik memotong. |
| Offset | `OFFSET` | Offset objek sejajar pada jarak tertentu (atau opsi Through titik lewat, Erase objek asli, Layer), mendukung Multiple dan Undo. Dipakai untuk membuat garis paralel sisi jalan. |
| Fillet | `FILLET` | Tikungan bulat antara dua objek atau seluruh sudut polyline (opsi Polyline), dengan Radius, Trim / No trim, dan Multiple. Shift+klik objek kedua = sudut tajam. |
| Chamfer | `CHAMFER` | Chamfer (potongan sudut) antara dua garis atau polyline: Distance (D1, D2), Polyline, Trim / No trim, Multiple. |
| Stretch | `STRETCH` | Regangkan objek: pilih dengan crossing-window (drag kanan ke kiri), lalu titik dasar dan titik tujuan atau Displacement. |
| Array | `ARRAY` | Susunan: Rectangular (jumlah baris, kolom, jarak antar baris dan kolom) atau Polar (titik pusat, jumlah item, sudut isi, rotasi item). |
| Explode | `EXPLODE` | Pecah polyline, block, atau dimensi menjadi objek penyusunnya. |
| Join | `JOIN` | Gabung beberapa garis, busur, atau polyline yang bersambung menjadi satu polyline: pilih objek sumber. |
| Break | `BREAK` | Putus objek: pilih objek lalu titik pertama dan kedua (opsi First point untuk mengganti titik pertama); lingkaran harus dipilih dengan dua titik berbeda. |
| Break at point | `BREAKATPOINT` | Putus objek di satu titik menjadi dua bagian tanpa celah. |
| Lengthen | `LENGTHEN` | Ubah panjang garis atau busur: opsi DElta (selisih panjang), Percent (persen panjang), Total (panjang akhir), atau drag. |
| Edit polyline | `PEDIT` | Edit polyline: pilih polyline (opsi Multiple); lalu opsi seperti Join (gabung objek), Width (lebar seragam), dan lainnya yang ditampilkan di command line. |
| Align | `ALIGN` | Sejajarkan objek terhadap objek lain dengan satu atau dua pasang titik sumber dan tujuan; untuk dua pasang ada pilihan Scale objects (Yes/No). |
| Delete duplicates | `OVERKILL` | Hapus objek ganda atau tumpang tindih (delete duplicates). |

### Panel Annotation

| Tombol | Perintah | Fungsi |
|---|---|---|
| Text | `MTEXT` | Teks multi-baris: dua sudut kotak teks, opsi Height / Rotation / Width, lalu editor isi teks. |
| Single-line text | `TEXT` | Teks satu baris: titik awal (opsi Justify / Style), tinggi teks, sudut rotasi, lalu isi teks. |
| Linear | `DIMLINEAR` | Dimensi linear horizontal/vertikal: dua titik asal garis ekstensi (atau pilih objek), lalu lokasi garis dimensi; opsi Mtext, Text, Angle, Horizontal, Vertical, Rotated. |
| Aligned | `DIMALIGNED` | Dimensi sejajar mengikuti garis antar dua titik (atau objek). |
| Radius | `DIMRADIUS` | Dimensi radius busur atau lingkaran. |
| Diameter | `DIMDIAMETER` | Dimensi diameter busur atau lingkaran. |
| Angular | `DIMANGULAR` | Dimensi sudut: dua garis, busur, lingkaran, atau tiga titik (titik sudut dan dua ujung), lalu lokasi busur dimensi. |
| Leader | `LEADER` | Leader (garis penunjuk + teks): klik titik pertama lalu titik-titik berikutnya, kemudian isi teks. |
| Continue | `DIMCONTINUE` | Lanjutkan rantai dimensi dari dimensi sebelumnya: tiap klik titik ekstensi kedua menambah satu dimensi (Undo / Select). |
| Baseline | `DIMBASELINE` | Dimensi baseline: dimensi bertingkat dari garis ekstensi pertama yang sama. |
| Dim style… | `DIMSTYLE` | Dialog gaya dimensi (tinggi teks, panah, dan lain-lain). |

### Panel Layers

| Tombol | Perintah | Fungsi |
|---|---|---|
| Layer properties | `LAYER` | Layer Properties Manager: tambah, hapus, ubah nama, warna, linetype, lineweight, on/off, freeze, lock, dan current. |
| Make current | `LAYMCUR` | Jadikan layer sebuah objek sebagai layer aktif (current): klik objeknya. |
| Layer off | `LAYOFF` | Matikan (off) layer dari objek yang dipilih. |
| Freeze | `LAYFRZ` | Bekukan (freeze) layer dari objek yang dipilih. |
| Lock | `LAYLCK` | Kunci (lock) layer dari objek yang dipilih. |
| Isolate | `LAYISO` | Isolasi layer: hanya layer objek terpilih yang tetap menyala. |
| Unisolate | `LAYUNISO` | Batalkan isolasi layer. |
| All on | `LAYON` | Nyalakan semua layer. |
| Thaw all | `LAYTHW` | Cairkan (thaw) semua layer. |
| Unlock all | `LAYULK` | Buka kunci semua layer. |

### Panel Properties

| Tombol | Perintah | Fungsi |
|---|---|---|
| Properties | `PROPERTIES` | Dialog properti objek terpilih (layer, warna, linetype, lineweight, geometri). |
| Match properties | `MATCHPROP` | Salin properti (layer, warna, linetype, lineweight, dll.) dari objek sumber ke objek tujuan; opsi Settings mengatur properti yang disalin. |
| Color | `COLOR` | Atur warna aktif untuk objek baru (ByLayer / ByBlock / indeks warna). |
| Linetype | `LINETYPE` | Atur linetype aktif untuk objek baru. |
| Lineweight | `LWEIGHT` | Atur lineweight aktif, dalam 1/100 mm (-1 = ByLayer). |

### Panel Inquiry

| Tombol | Perintah | Fungsi |
|---|---|---|
| Distance | `DIST` | Ukur jarak antara dua titik (jarak, sudut, dan delta ditampilkan di command line). |
| Area | `AREA` | Hitung luas: klik titik-titik sudut (total ditampilkan saat Enter) atau opsi Object. |
| List | `LIST` | Tampilkan data lengkap objek terpilih di command line. |
| ID point | `ID` | Tampilkan koordinat titik yang diklik. |
| Purge | `PURGE` | Buang definisi yang tidak terpakai (layer, block, dan lainnya). |
| Regen | `REGEN` | Gambar ulang kanvas. |

### Panel View

| Tombol | Perintah | Fungsi |
|---|---|---|
| Zoom extents | `ZOOM (opsi Extents)` | Zoom: window (dua sudut), faktor skala (nX), All, Center, Extents, Previous, Scale, Object. |
| Zoom window | `ZOOM (opsi Window)` | Zoom: window (dua sudut), faktor skala (nX), All, Center, Extents, Previous, Scale, Object. |
| Zoom previous | `ZOOM (opsi Previous)` | Zoom: window (dua sudut), faktor skala (nX), All, Center, Extents, Previous, Scale, Object. |
| Pan | `PAN` | Geser tampilan: titik dasar lalu titik kedua; atau tahan tombol tengah mouse. |

### Panel Drawing file

| Tombol | Perintah | Fungsi |
|---|---|---|
| New | `NEW` | Mulai gambar baru. |
| Open… | `OPEN` | Buka file DXF. |
| Save | `QSAVE` | Simpan gambar (ke file yang sudah dipilih). |
| Save as… | `SAVEAS` | Simpan gambar dengan nama baru. |
| Plot / PDF / PNG | `PLOT` | Cetak atau ekspor ke PDF/PNG (skala dan kertas diatur di dialog). |
| Settings… | `DSETTINGS` | Drafting Settings: pilihan object snap (endpoint, midpoint, center, intersection, perpendicular, tangent, nearest, quadrant, node, insertion), polar tracking, dan snap/grid. |
| Undo | `UNDO` | Batalkan perintah gambar terakhir. |
| Redo | `REDO` | Ulangi yang dibatalkan. |
| Help / commands | `HELP` | Tampilkan daftar semua perintah per kategori beserta aliasnya di command line. |

### Panel SWMM link

| Tombol | Perintah | Fungsi |
|---|---|---|
| Network → drawing | `FROMMODEL` | Salin geometri jaringan SWMM yang sedang terbuka (node, saluran, catchment) ke gambar pada layer SWMM_LINK / SWMM_NODE / SWMM_TEXT. |
| Drawing → SWMM | `TOMODEL` | Kirim gambar ini sebagai input SWMM: dialog peran layer lalu impor jadi model (seperti Insert &gt; CAD (DXF)). |
| Drawing as backdrop | `BACKDROP` | Pakai gambar ini sebagai latar berskala di bawah jaringan di peta 2D. |

## 2.4 Tab Insert


### Panel Import

| Tombol | Shortcut | Fungsi |
|---|---|---|
| CAD (DXF) | Shift+Q | Impor DXF/DWG menjadi komponen SWMM. Pilih file, atur peran tiap layer (tebakan otomatis dari nama layer: pipa/saluran, node, catchment, jalan, elevasi, reservoir, inlet, outlet, overflow, abaikan), satuan gambar, toleransi snap, penampang default, % impervious, lebar jalan, parameter reservoir/spillway/orifice. Opsi 'Replace the open network' mengganti jaringan yang terbuka (hujan dan opsi tetap). |

### Panel Backdrop

| Tombol | Shortcut | Fungsi |
|---|---|---|
| Add backdrop | Ctrl+Shift+A | Tambah latar di bawah jaringan: DXF (terskala), PDF, atau gambar. Isian: file, halaman (PDF), resolusi render (dpi), skala plot 1:n, satuan gambar. |
| Calibrate (2 points) | Ctrl+Shift+C | Kalibrasi latar: klik dua titik di gambar, lalu isi koordinat nyata kedua titik (posisi + skala + rotasi), atau hanya jarak nyata A-B (skala saja, titik A tetap). Titik bisa diambil dari node model. |
| Manage | Ctrl+Shift+M | Manajer backdrop. Tabel: Show, Name, Type (AutoCAD/image/PDF), Opacity, Status (calibrated / NOT calibrated). Tombol: Add, Remove, Zoom to, Calibrate, Place / scale, Layers, Lock/unlock. |
| Place / scale | Ctrl+Shift+L | Atur posisi dan skala latar: skala (m per unit gambar), rotasi, offset X dan Y, skala berdasarkan m/pixel atau skala plot, dpi, sudut kiri bawah, dan tombol Fit to model extent. |
| DXF layers | Ctrl+Shift+D | Pilih layer DXF latar mana yang ditampilkan. |
| Unload all | Ctrl+Shift+U | Lepas semua backdrop dari proyek. |

### Panel Link BIM

| Tombol | Shortcut | Fungsi |
|---|---|---|
| IFC footprints | Ctrl+Shift+I | Pakai model IFC sebagai latar 2D (jejak/outline bangunan). |

### Panel Road

| Tombol | Shortcut | Fungsi |
|---|---|---|
| Road design | Ctrl+Shift+R | Dialog desain penampang jalan (ROW) dan posisi saluran: tabel strip (jenis, lebar, kemiringan %) sisi kanan dan kiri, kiri bisa mencerminkan kanan; pratinjau penampang dengan saluran di strip SALURAN. Tombol: From CAD (DXF), From PDF (baca angka dimensi), Save section, Apply to road, New road (dari gambar di peta, daftar XY, atau layer CAD), Edit road widths, Delete road. |

### Panel Terrain

| Tombol | Shortcut | Fungsi |
|---|---|---|
| Ground from DEM | Ctrl+Shift+G | Muat DEM (GeoTIFF, ASCII grid, XYZ, atau DXF dengan titik/polyline berelevasi atau teks angka) untuk terrain 3D dan untuk mengisi elevasi tanah node. Pilihan: layer DXF, hanya node yang belum punya ground, load untuk 3D saja atau load + set elevasi, hapus terrain. Delineasi DAS dari DEM tidak ada. |

### Panel Families

| Tombol | Shortcut | Fungsi |
|---|---|---|
| Family Manager | Ctrl+Shift+F | Manajer tipe ala Revit untuk tiga kategori: Road (ROW), Channel, dan Raise. Edit satu tipe sekali, semua instance mengikuti (Save type). Tombol: New (duplicate), Delete, Save type, Apply to selection, Road designer. Kolom 'Used by' menunjukkan pemakai tipe. |

## 2.5 Tab Analyze


### Panel Simulation

| Tombol | Shortcut | Fungsi |
|---|---|---|
| Run | Ctrl+Shift+N | Jalankan simulasi SWMM (mesin SWMM 5.2.4) pada model yang terbuka, lalu hasil tersedia di peta, tabel, laporan, 3D, dan animasi. Shortcut F5 atau F9. |
| Options | Ctrl+Shift+O | Opsi simulasi: satuan debit (CFS/GPM/MGD/CMS/LPS/MLD), model infiltrasi, routing (STEADY/KINWAVE/DYNWAVE), link offsets (DEPTH/ELEVATION), tanggal dan jam mulai dan selesai, step waktu runoff basah dan kering, routing, dan pelaporan, serta Allow ponding. |
| Check model | Ctrl+Shift+H | Audit model: ujung buntu, reservoir tanpa outlet, inlet reservoir terlalu besar, lebar ekstrem, saluran pendek-lebar, slope datar atau negatif, node dangkal, dan lainnya. Hasil di tab Model check dengan severity, kode, objek, koordinat, detail, dan saran. |
| Check CAD input | Ctrl+Shift+E | Periksa file CAD layout saluran sebelum dipakai: celah dan ujung tak tersambung, silang tanpa titik, garis dobel, dan node tak tepat di garis. Meminta file DXF dan nama layer saluran. |

### Panel Results on map

| Tombol | Shortcut | Fungsi |
|---|---|---|
| Links Q/Qfull | Q | Warnai saluran di peta menurut Q maksimum / Q penuh (butuh hasil run). Shortcut Q. |
| Nodes depth | N | Warnai node di peta menurut kedalaman maksimum / kedalaman yang diizinkan. Shortcut N. |
| Capacity / flooding | Ctrl+Shift+T | Warnai saluran menurut kelas kapasitas (hijau aman, kuning mendekati, jingga lewat kapasitas, merah banjir) dan tandai node banjir dengan merah. |
| Problems list | Ctrl+Shift+B | Buka panel Problems dengan tiga tab: Flooded nodes (node, tipe, banjir puncak, kedalaman maks, rim depth), Channels over / near capacity (saluran, status Near / OVER / FLOODING, Q max, Q full, Q/Qfull, V max, B x H, node ujung yang banjir), dan ROW clashes (benturan saluran dengan trotoar / utility, beserta luas overlap). Tombol Show on map dan Save list (.csv). |
| Clear colors | Shift+C | Hapus pewarnaan hasil dari peta. |

### Panel Reports

| Tombol | Shortcut | Fungsi |
|---|---|---|
| Status | Ctrl+Shift+J | Laporan status run: ringkasan kontinuitas dan daftar error/warning dari file .rpt. |
| Time series | Ctrl+Shift+K | Grafik deret waktu: pilih jenis objek, nama (sampai 12 objek), dan variabel. |
| Profile | Ctrl+Shift+Q | Grafik profil memanjang: pilih Start node dan End node; jalur antara keduanya dicari otomatis dan diplot. |
| Table | Ctrl+Shift+V | Tabel hasil per variabel untuk semua node atau semua saluran sepanjang waktu. |
| Statistics | Ctrl+Shift+W | Statistik tiap objek terpilih: nilai maksimum, waktu terjadinya, dan ringkasan lain dari deret waktu. |

### Panel Quantities

| Tombol | Shortcut | Fungsi |
|---|---|---|
| Volumes / top of ditch | Ctrl+Shift+X | Kuantitas per saluran: beton dinding dan dasar, lean concrete, galian, urugan, bekisting; parameter tebal dinding, tebal dasar, tebal atap (tertutup), lean concrete, ruang kerja per sisi. Di sini juga puncak dinding semua saluran bisa diatur terhadap jalan, tepi node, atau elevasi mutlak (Apply to all channels). Ekspor CSV. |
| Top elevation flat / sloped | Shift+T | Tabel puncak (top) tiap saluran untuk dua kondisi: jalan datar (satu elevasi untuk seluruh saluran) dan jalan miring (ikut kemiringan jalan); terapkan ke semua saluran, ekspor CSV. Ada opsi elevasi jalan datar tetap. |
| Precast fit add / cut | Shift+U | Per saluran: unit precast, tinggi yang harus DITAMBAH di atas unit, jumlah yang harus DIPOTONG, dan dinding yang menonjol di atas tanah. Batas: lebar saluran maks, saluran per jalan maks, tinggi dinding maks. Tombol Auto-size units from last run dan Export CSV. |

### Panel Studies

| Tombol | Shortcut | Fungsi |
|---|---|---|
| Scenario manager | Ctrl+Shift+Y | Simpan versi model sebagai skenario, jalankan semuanya, dan bandingkan debit puncak, banjir, kapasitas, dan beton berdampingan (sel hijau = lebih baik, merah = lebih buruk). |
| Calibration | Ctrl+Alt+C | Kalibrasi: muat deret observasi CSV, pilih elemen, atur pengali parameter (subcatchment, saluran, hujan; 1,00 = apa adanya), Run, lihat NSE / RMSE / PBIAS / R² / KGE, lalu Apply to model atau Reset. |

## 2.6 Tab Animate


### Panel Player

| Tombol | Shortcut | Fungsi |
|---|---|---|
| Play / Pause | Ctrl+Alt+P | Putar atau jeda animasi hasil simulasi (F6). Perlu hasil run. |
| Step back | Ctrl+Alt+S | Mundur satu frame. |
| Step forward | Ctrl+Alt+T | Maju satu frame. |
| Rewind | Ctrl+Alt+R | Kembali ke frame pertama. |

### Panel Display

| Tombol | Shortcut | Fungsi |
|---|---|---|
| Animation panel | Ctrl+Alt+A | Tampilkan atau sembunyikan dock Animation. |
| Depth + Q/Qfull | Ctrl+Alt+D | Preset tampilan: node diwarnai kedalaman, saluran diwarnai Q/Qfull. |
| Flow | Ctrl+Alt+F | Preset tampilan: saluran diwarnai debit (Flow). |
| Head + velocity | Ctrl+Alt+H | Preset tampilan: node diwarnai head, saluran diwarnai kecepatan. |

### Panel Export

| Tombol | Shortcut | Fungsi |
|---|---|---|
| Animation GIF / MP4 | Ctrl+Alt+N | Ekspor animasi: Source, frame awal dan akhir, sub-step per frame (kehalusan), frame per detik, lebar piksel, format GIF atau MP4. |
| Save frame | Ctrl+Alt+V | Simpan frame yang sedang tampil sebagai PNG (dari 3D bila tab 3D aktif, kalau tidak dari peta 2D). |

## 2.7 Tab 3D


### Panel Views

| Tombol | Shortcut | Fungsi |
|---|---|---|
| 3D view | Ctrl+Alt+I | Buka tab 3D View. |
| Iso | Ctrl+Alt+O | Pandangan isometrik. |
| Top | Ctrl+Alt+B | Pandangan atas (denah). |
| Front | Ctrl+Alt+E | Pandangan depan (menghadap utara). |
| Side | Ctrl+Alt+G | Pandangan samping (menghadap barat). |
| Fit | Ctrl+Alt+J | Zoom ke seluruh model. |

### Panel Display

| Tombol | Shortcut | Fungsi |
|---|---|---|
| Ortho | Ctrl+Alt+K | Proyeksi ortografik atau perspektif. |
| Water | Ctrl+Alt+W | Tampilkan muka air di saluran (animasi sinkron dengan player). |
| Wire- frame | Ctrl+Alt+M | Tampilan kerangka kawat. |

### Panel Export

| Tombol | Shortcut | Fungsi |
|---|---|---|
| Save image | Ctrl+Alt+L | Simpan gambar tampilan 3D sebagai PNG. |
| IFC model | Ctrl+Alt+Q | Ekspor model IFC4 (sama dengan BIM &gt; IFC4 model). |
| STEP solids | Ctrl+Alt+U | Ekspor solid 3D precast berwarna (sama dengan BIM &gt; STEP solids). |

## 2.8 Tab BIM


### Panel Export

| Tombol | Shortcut | Fungsi |
|---|---|---|
| IFC4 model | Ctrl+Alt+X | Ekspor jaringan sebagai IFC4 untuk Revit atau Navisworks. Koordinat digeser ke dekat asal; pergeseran ditampilkan. |
| STEP solids | Ctrl+Alt+Y | Solid 3D precast (U80 sampai U300, unit paralel, tinggi dinding sampai top), bak, outfall, dan reservoir dalam format STEP berwarna (OpenCASCADE); warna mengikuti hasil run terakhir. |
| Profile sheet | Alt+Shift+P | Profil memanjang dari satu node ke hilir sampai outfall: PDF + DXF + CSV. |
| JSON (Dynamo) | Alt+Shift+J | Ekspor model ke JSON untuk Dynamo atau skrip. |
| Schedules (CSV) | Alt+Shift+S | Ekspor tabel jadwal (node, saluran, dll.) sebagai CSV ke satu folder. |
| Concrete take-off | Alt+Shift+C | Take-off beton, sambungan (joint), bekisting, tulangan, dan bedding per saluran plus bak; satu file CSV. |

### Panel Update from BIM

| Tombol | Shortcut | Fungsi |
|---|---|---|
| Read IFC parameters | Alt+Shift+R | Baca parameter SWMMStudio_* yang sudah diedit di IFC dan terapkan balik ke model. |
| IFC footprints | Alt+Shift+I | Pakai IFC sebagai latar 2D (sama dengan Insert &gt; IFC footprints). |

## 2.9 Tab View


### Panel Zoom

| Tombol | Shortcut | Fungsi |
|---|---|---|
| Zoom in | Alt+Shift+O | Perbesar peta 2D (x1,25). |
| Zoom out | Alt+Shift+M | Perkecil peta 2D (x0,8). |
| Full extent | Alt+Shift+F | Tampilkan seluruh model di peta 2D. |

### Panel Windows

| Tombol | Shortcut | Fungsi |
|---|---|---|
| Tile | Alt+Shift+T | Susun jendela laporan yang terbuka berdampingan. |
| Cascade | Alt+Shift+A | Susun jendela laporan bertumpuk. |
| Close all | Alt+Shift+L | Tutup semua jendela laporan. |

### Panel Interface

| Tombol | Shortcut | Fungsi |
|---|---|---|
| Project Browser | Alt+Shift+E | Tampilkan atau sembunyikan dock Project Browser. |
| Properties | Alt+Shift+B | Tampilkan atau sembunyikan dock Properties. |
| Focus canvas | Alt+Shift+U | Mode fokus (F11): sembunyikan panel samping, panel bawah, ribbon, dan toolbar sehingga kanvas memenuhi jendela; panggil lagi untuk kembali. |
| Collapse ribbon | Alt+Shift+N | Lipat ribbon jadi satu baris tab (juga dengan klik dua kali pada nama tab). |
| Edit toolbar | Alt+Shift+D | Tampilkan atau sembunyikan toolbar Edit di atas peta 2D. |
| Classic menus | Alt+Shift+G | Tampilkan atau sembunyikan menu klasik ala SWMM (File, Edit, View, Project, Report, Tools, Window, Help). |
| Map display | Alt+Shift+Y | Opsi tampilan peta: ukuran node, lebar link, latar (Light/White/Dark), dan lapisan yang ditampilkan. |

## 2.10 Tab Manage


### Panel Project

| Tombol | Shortcut | Fungsi |
|---|---|---|
| Summary | Alt+Shift+H | Ringkasan proyek: jumlah tiap jenis objek. |
| Details | Alt+Shift+K | Rincian proyek: judul, jumlah objek, total panjang saluran, total luas subcatchment, dan lainnya. |

### Panel Settings

| Tombol | Shortcut | Fungsi |
|---|---|---|
| Preferences | Alt+Shift+Q | Preferensi program: aperture snap, hitung panjang saluran otomatis dari koordinat node, folder file bantuan. |
| Tools | Alt+Shift+V | Konfigurasi alat eksternal yang muncul di menu Tools (teks menu + perintah; {inp} = path .inp, {rpt} = path laporan). |

### Panel Help

| Tombol | Shortcut | Fungsi |
|---|---|---|
| User guide | Alt+Shift+W | Buka berkas panduan (UserGuide.chm) dari folder bantuan yang diatur di Preferences. |
| Units | Alt+Shift+X | Daftar satuan yang dipakai SWMM Studio. |

### Panel Package

| Tombol | Shortcut | Fungsi |
|---|---|---|
| Package project | Ctrl+Alt+Shift+P | Zip model, data jalan, dan backdrop (opsional beserta hasil .rpt/.out) menjadi satu berkas untuk dikirim. |
| Open package | Ctrl+Alt+Shift+O | Ekstrak paket proyek ke folder lalu buka modelnya. |

### Panel Views

| Tombol | Shortcut | Fungsi |
|---|---|---|
| Family schedule | Ctrl+Alt+Shift+F | Tabel saluran dengan tipe family, phase, ukuran, kelas ROW, dan clash: urutkan, saring, simpan CSV. |
| Color by parameter | Ctrl+Alt+Shift+C | Warnai saluran menurut tipe Channel, tipe Raise, Phase, ukuran (B x H), lebar, tinggi, kelas ROW, jalan, atau clash. Centang nilai untuk menyaring; atur Phase (New / Existing / Demolished) saluran terpilih. Reset colors mengembalikan. |
| Section callout | Ctrl+Alt+Shift+S | Potongan melintang ROW dengan lebar sebenarnya di satu station jalan, saluran yang terpotong ikut digambar (U-ditch dengan dinding meruncing, haunch, bedding, lean concrete, tinggi sama dengan trotoar), arsiran tanah dilubangi di galian, kemiringan melintang jalan (i %), dimensi dalam mm. Pilih jalan, station, dan 'Channel detail'. |

# 3. Menu klasik

Menu ini mengikuti susunan EPA SWMM 5.2. Sebagian besar item hanya jalan pintas ke fungsi yang sama dengan tombol ribbon. Item File > Reopen berisi daftar file terakhir yang dibuka dan berubah-ubah.


## 3.1 Menu File

| Item | Fungsi |
|---|---|
| New | Buat model kosong baru. Bila ada perubahan belum tersimpan, muncul konfirmasi. |
| Open… | Buka file SWMM .inp. Data jalan (.road.json) dan reservoir (.site.json) dengan nama sama di folder yang sama ikut dimuat bila ada. |
| Save | Simpan model ke .inp yang terbuka. |
| Save As… | Simpan model dengan nama baru. |
| Import CAD (DXF)… | Sama dengan Insert &gt; CAD (DXF): impor DXF menjadi model. |
| Export &gt; Map as DXF (scaled channels)… | Ekspor peta jadi DXF berskala: saluran digambar selebar dan setinggi aslinya, lengkap dengan dinding, reservoir, catchment, jalan. Dialog menanyakan skala plot (misal 1:500), satuan, dan tebal dinding. |
| Export &gt; Map as image (PNG)… | Simpan peta 2D yang tampil sekarang sebagai gambar PNG. |
| Export &gt; Status report (.rpt)… | Salin file laporan status (.rpt) dari run terakhir ke lokasi pilihan. Perlu simulasi sudah dijalankan. |
| Export &gt; Road data… | Simpan data jalan (as, profil, section, placement) ke file .road.json. |
| Reload .inp from disk | Baca ulang .inp dari disk, berguna kalau file diubah dari luar (misalnya lewat MCP). Setelah itu jalankan simulasi lagi. |
| Open road data (.road.json)… | Muat data jalan dari file .road.json; section khusus ikut terdaftar. |
| Page Setup… | Atur kertas dan orientasi untuk cetak peta. |
| Print Preview… | Pratinjau cetak peta 2D. |
| Print… | Cetak peta 2D yang tampil sekarang (diskalakan muat ke halaman). |
| Exit | Keluar dari program (konfirmasi bila ada perubahan belum tersimpan). |

## 3.2 Menu Edit

| Item | Fungsi |
|---|---|
| Undo | Batalkan edit terakhir (Ctrl+Z). |
| Redo | Ulangi edit yang dibatalkan (Ctrl+Y). |
| Redo (alt) | Alternatif Redo dengan Ctrl+Shift+Z. |
| Undo history… | Daftar riwayat edit; pilih satu untuk kembali ke titik itu. |
| Copy map to clipboard | Salin gambar peta 2D ke clipboard. |
| Select Object | Aktifkan alat Select. |
| Select Region | Aktifkan alat Region (seleksi kotak). |
| Select All | Pilih semua node dan saluran; jumlahnya ditampilkan di status bar. |
| Find Object… | Cari objek berdasarkan nama: pilih jenis (Node, Link, atau Subcatchment) dan namanya. Peta langsung pindah ke objek itu dan memilihnya. |
| Edit Object… | Buka properti objek terpilih (F2). |
| Delete Object Del | Hapus objek terpilih (tombol Delete). |
| Reverse selected channel | Balik arah saluran terpilih. |
| Orient all channels downhill | Balik semua saluran yang dasarnya menanjak agar mengalir turun. |
| Connect channel beds to junction inverts | Nolkan offset hulu dan hilir semua saluran. |
| Group Edit… | Dialog ubah banyak objek (lihat Modify &gt; Group edit). |
| Group Delete | Hapus semua objek terpilih dengan konfirmasi. |

## 3.3 Menu View

| Item | Fungsi |
|---|---|
| Dimensions… | Atur kotak tampilan peta dengan mengetik koordinat Lower-left X, Lower-left Y, Upper-right X, Upper-right Y (Map Dimensions). |
| Backdrop &gt; Add Backdrop (AutoCAD / PDF / Image)… | Tambah latar DXF, PDF, atau gambar. |
| Backdrop &gt; Manage Backdrops… | Manajer latar. |
| Backdrop &gt; Calibrate (2 points)… | Kalibrasi latar dengan dua titik. |
| Backdrop &gt; Place / Scale… | Atur posisi dan skala latar. |
| Backdrop &gt; DXF Layers… | Pilih layer latar DXF yang tampil. |
| Backdrop &gt; Unload All | Lepas semua latar. |
| Pan | Aktifkan alat geser peta. |
| Zoom In | Perbesar peta. |
| Zoom Out | Perkecil peta. |
| Full Extent | Tampilkan seluruh model. |
| Query… | Cari saluran atau node menurut kondisi (dialog Map Query: Find = Links atau Nodes, Whose = properti, Is = Above / Below / Equal to, Value). Properti Links: Slope (%), Length, Height, Width, Manning n, Max Q/Qfull dan Max velocity (dua terakhir butuh hasil run). Properti Nodes: Invert elevation, Max depth, Invert + max depth (rim). Yang cocok langsung terpilih sehingga bisa dilanjutkan dengan Group Edit atau Group Delete. |
| Objects &gt; Subcatchments | Tampilkan atau sembunyikan catchment di peta. |
| Objects &gt; Nodes | Tampilkan atau sembunyikan node. |
| Objects &gt; Links | Tampilkan atau sembunyikan saluran. |
| Objects &gt; Labels | Tampilkan atau sembunyikan label nama. |
| Objects &gt; Peak flow labels (m³/s) | Tampilkan debit puncak tiap saluran sebagai label (butuh hasil run). |
| Objects &gt; Backdrop | Tampilkan atau sembunyikan latar. |
| Objects &gt; Road centerlines | Tampilkan atau sembunyikan as jalan dan strip ROW. |
| Legends &gt; Color links by &gt; None | Saluran tidak diwarnai menurut hasil. |
| Legends &gt; Color links by &gt; Capacity check (OK / near / over / flooding) | Warna kelas kapasitas saluran: OK, mendekati, melebihi, banjir. |
| Legends &gt; Color links by &gt; Max Q / full flow | Warna menurut Q maks / Q penuh. |
| Legends &gt; Color links by &gt; Max velocity | Warna menurut kecepatan maksimum. |
| Legends &gt; Color nodes by &gt; None | Node tidak diwarnai menurut hasil. |
| Legends &gt; Color nodes by &gt; Flooded nodes (red) | Node banjir berwarna merah. |
| Legends &gt; Color nodes by &gt; Max depth / max allowed | Warna menurut kedalaman maks dibanding kedalaman yang diizinkan. |
| Legends &gt; Color nodes by &gt; Max overflow | Warna menurut limpasan (overflow) maksimum. |
| Toolbars &gt; Map toolbar (scale, snap) | Tampilkan atau sembunyikan toolbar skala dan snap di atas peta. |
| Toolbars &gt; Edit toolbar | Tampilkan atau sembunyikan toolbar Edit. |

## 3.4 Menu Project

| Item | Fungsi |
|---|---|
| Catchment discharge points / split… | Dialog titik buang catchment dan pembagian debit (lihat Drainage &gt; Split flow). |
| Catchment outlets (CO_ junctions)… | Buat junction CO_ pengumpul untuk tiap catchment. |
| Reservoir water balance… | Neraca air reservoir. |
| Mark selected node: outlet to reservoir | Tandai node terpilih sebagai pintu masuk reservoir. |
| Mark selected node: ordinary outlet | Tandai node terpilih sebagai outlet biasa. |
| Summary… | Ringkasan jumlah objek proyek. |
| Details… | Rincian proyek (judul, jumlah, total panjang, total luas). |
| Defaults… | Nilai awal objek baru. |
| Simulation Options… | Opsi simulasi. |
| Design Rainfall… | Hujan rencana intensitas konstan. |
| Add Object &gt; Junction | Alat + Junction. |
| Add Object &gt; Outfall | Alat + Outfall. |
| Add Object &gt; Storage Unit (reservoir) | Alat + Reservoir. |
| Add Object &gt; Conduit (draw channels) | Alat + Channel. |
| Add Object &gt; Subcatchment | Alat + Catchment. |
| Add Object &gt; Link catchment to node / channel | Alat Link catchment. |
| Add Object &gt; Split catchment (cut line) | Alat Split catchment. |
| Run Simulation | Jalankan simulasi (F5). File .inp disimpan dulu sebelum run. |

## 3.5 Menu Report

| Item | Fungsi |
|---|---|
| Capacity / flooding map | Warnai peta menurut kapasitas dan banjir. |
| Problems list (flooded nodes, over-capacity channels) | Buka panel Problems. |
| Status | Laporan status run (isi .rpt). |
| Summary &gt; Node depths | Tabel ringkasan kedalaman tiap node. |
| Summary &gt; Node flooding | Tabel ringkasan banjir node. |
| Summary &gt; Link flows | Tabel ringkasan debit tiap saluran. |
| Summary &gt; Conduit surcharge | Tabel ringkasan saluran yang tenggelam (surcharge). |
| Graph &gt; Time Series… | Grafik deret waktu. |
| Graph &gt; Scatter… | Grafik sebar: dua variabel (sumbu X dan Y) dari dua objek, masing-masing dipilih lewat dialog yang sama dengan Time Series. |
| Graph &gt; Profile… | Grafik profil memanjang. |
| Table &gt; By Object… | Tabel hasil untuk satu objek sepanjang waktu. |
| Table &gt; By Variable… | Tabel hasil satu variabel untuk semua objek. |
| Statistics… | Statistik objek terpilih. |

## 3.6 Menu Tools

| Item | Fungsi |
|---|---|
| Program Preferences… | Preferensi program. |
| Map Display Options… | Opsi tampilan peta. |
| Configure Tools… | Konfigurasi alat eksternal. |

## 3.7 Menu Window

| Item | Fungsi |
|---|---|
| Tile | Susun jendela laporan berdampingan. |
| Cascade | Susun jendela laporan bertumpuk. |
| Close All | Tutup semua jendela laporan. |

## 3.8 Menu Help

| Item | Fungsi |
|---|---|
| Help Topics | Buka UserGuide.chm dari folder bantuan (F1). Folder diatur di Tools &gt; Program Preferences; file bantuan EPA SWMM harus disalin ke sana. |
| How Do I… | Kotak ringkasan cara kerja dasar. |
| Units of Measurement | Daftar satuan. |
| Error Messages | Membuka UserGuide.chm (sama dengan Help Topics). |
| Tutorials &gt; Introductory Tutorial | Membuka BasicTutorial.chm dari folder bantuan. |
| Tutorials &gt; Inlets Tutorial | Membuka InletsTutorial.chm dari folder bantuan. |
| About SWMM Studio | Info versi dan mesin hitung (EPA SWMM 5.2.4). |

**File > Reopen** menampilkan daftar file model terakhir; klik satu untuk membukanya.

# 4. Halaman dan tab

## 4.1 Tab 2D Network

Peta utama. Di atasnya ada dua baris toolbar.

**Baris peta:**

| Kontrol | Fungsi |
|---|---|
| Kotak skala | Pilih skala tampilan 1:100 sampai 1:10000 (100, 200, 250, 500, 1000, 1500, 2000, 2500, 5000, 10000) atau ketik sendiri. |
| Fit | Zoom ke seluruh model. |
| Snap (F3) | Aktifkan snap. Bila mati, klik jatuh tepat di titik kursor. |
| Node, Endpoint, Midpoint, Intersection, Nearest | Mode snap yang aktif: ke node model, ujung garis, titik tengah, perpotongan, atau titik terdekat pada garis. |
| Measure | Alat ukur jarak: klik titik-titik, total ditampilkan; klik kanan atau Esc menghapus ukuran yang sedang berjalan. |
| Kotak koordinat (Go to X, Y) | Ketik "x, y" lalu Enter untuk pindah ke koordinat itu. |

**Baris Edit:** Select, Region, Pan, + Junction, + Outfall, + Reservoir, + Channel, Move, + Catchment, Split catchment, Link catchment, + Road, Delete. Fungsi masing-masing sama dengan tombol ribbon yang bernama sama (lihat Modify dan Drainage). Tooltip tiap tombol menjelaskan langkah klik.

## 4.2 Tab Node dan Link

Tabel semua node dan semua saluran. Klik dua kali satu baris untuk membuka dialog edit objek itu. Dipakai untuk pemeriksaan cepat nilai invert, kedalaman, panjang, dan penampang.

## 4.3 Tab Results

Dua tabel hasil dari run terakhir: **Link** (Q max, Q full, Q/Qfull, Max V m/s) dan **Node** (Max depth m, Max HGL m, Max overflow). Perlu simulasi sudah dijalankan.

## 4.4 Tab Report (.rpt)

Isi lengkap laporan SWMM dari run terakhir (kontinuitas, ringkasan node dan link, peringatan).

## 4.5 Tab Road & Section

Penampang melintang jalan di satu station: pilih saluran lewat kotak pilihan di atas, geser slider untuk memilih station di sepanjang saluran. Menampilkan strip ROW, saluran yang terpotong, dan elevasi. Dipakai bersama Insert > Road design dan Manage > Section callout.

## 4.6 Tab Model check

Tombol **Check model (Ctrl+K)**, **Check CAD input (DXF)…**, **Export list (.csv)…**, dan kotak centang **include simulation results**. Tabelnya berkolom Severity, Code, Object, X, Y, Detail, Suggestion. Klik dua kali satu baris untuk pindah ke objeknya di peta.

## 4.7 Tab 3D View

Pandangan 3D jaringan. Tombol: **Iso, Top, Front, Side, Fit**. Kotak centang:

| Kotak | Fungsi |
|---|---|
| Ortho | Proyeksi ortografik bila dicentang, perspektif bila tidak. |
| Water | Muka air di saluran, mengikuti hasil simulasi. |
| Labels | Label nama objek. |
| Catchments | Poligon catchment. |
| Backdrop | Latar (DXF/gambar) di bidang tanah. |
| Wireframe | Kerangka kawat. |
| Capacity colors | Saluran diwarnai kelas kapasitas. |
| Chambers | Bak kontrol dan manhole. |
| Terrain | Permukaan terrain dari DEM bila sudah dimuat. |
| Rain | Efek hujan. |
| Flow particles | Partikel aliran di saluran. |
| Shadows, Edges | Bayangan dan garis tepi objek. |

Selain itu ada dua isian angka: **pembesaran vertikal** (vertical exaggeration) dan **elevasi bidang tanah**, serta pilihan **renderer**: *Realistic (OpenGL)* atau *Fast (software)*. Mouse: drag = orbit, Shift+drag atau drag kanan = geser, roda = zoom.

## 4.8 Tab Drawing

Editor CAD bergaya AutoCAD (lihat bagian 6). Di atas kanvas ada: tombol **Layers…**, pilihan layer, warna, linetype, dan lineweight aktif (untuk objek baru), tombol **Properties** dengan pilihan yang sama untuk objek terpilih, dan baris perintah. Tombol status di bawah:

| Tombol | Shortcut | Fungsi |
|---|---|---|
| SNAP | F9 | Snap grid |
| GRID | F7 | Tampilkan grid |
| ORTHO | F8 | Kunci horizontal/vertikal |
| POLAR | F10 | Polar tracking |
| OSNAP | F3 | Object snap; klik kanan membuka Drafting Settings |
| DYN | F12 | Dynamic input |
| LWT | - | Tampilkan ketebalan garis |

## 4.9 Dock Properties

Isi berubah menurut pilihan:

- **Tanpa pilihan (Project)**: satuan debit, routing, offsets, jumlah node dan saluran.
- **Node**: nama, invert, max depth, ground, inflow, dan lainnya, tombol Apply.
- **Saluran (Channel)**, dibagi per bagian:
  - *Section*: Shape (RECT_OPEN / RECT_CLOSED / TRAPEZOIDAL / CIRCULAR), Height/diameter, Bottom width, Side slope H:V.
  - *Constraints*: Length, Bed EL upstream dan downstream (bisa berupa "= junction X"), Slope (%).
  - *Material*: Manning n.
  - *Family types (Type Selector)*: Channel type (none / Precast U / Cor di tempat), Raise type (none / Top = jalan + 15 cm / Top = jalan + 30 cm / Top = tanah + 15 cm), Phase (New / Existing / Demolished), tombol Apply types.
  - *Elevations*: Bed EL up/down, Top EL upstream dan downstream, tombol Set top to these elevations, dan Edit profile (size, wall, rebar, joints)….
  - *Auto top from road / ground*: Reference (Road surface, Node rim, atau Absolute elevation), Top above reference, tombol Apply FLAT-road top, Apply SLOPED-road top, dan Set wall height to this top; menampilkan tinggi dinding yang diperlukan untuk kedua kondisi.
  - *Precast*: unit terpilih, tinggi yang diperlukan, tinggi yang harus ditambah di atas unit (ADD) atau dipotong (CUT), dan Top EL.
  - *Design components*: daftar komponen dan tombol + Control box, + Drop, + Stepped channel, + Culvert.
- **Catchment**: area, % impervious, flow width, slope, rain gage, drains to, dan hasil.

## 4.10 Dock Problems

Tiga tab (Flooded nodes, Channels over / near capacity, ROW clashes) dengan tombol **Show on map** dan **Save list (.csv)…**. Klik dua kali baris untuk pindah ke objeknya di peta.

## 4.11 Dock Animation

Pemutar hasil: tombol play/pause (F6), step, rewind, slider waktu, kecepatan 0,25x sampai 8x, **Loop**, **Smooth**, pilihan variabel untuk node dan untuk saluran, **Flow motion**, **Width ∝ flow**, **Export animation**, dan **Save frame**.


# 5. Referensi dialog

Daftar dialog utama beserta isiannya.

| Dialog | Dibuka dari | Isian dan fungsi |
|---|---|---|
| Defaults | Drainage > Defaults | Bentuk penampang, tinggi, lebar dasar, Manning n, max depth junction, kemiringan dasar untuk invert otomatis, kedalaman maks dan luas reservoir. |
| Design Rainfall | Drainage > Rainfall | Intensitas konstan (mm/jam) dan durasi (menit); total hujan dihitung. |
| Simulation Options | Analyze > Options | Satuan debit, model infiltrasi, routing, link offsets, tanggal dan jam mulai/selesai, step waktu, Allow ponding. |
| Program Preferences | Manage > Preferences | Aperture snap, hitung panjang saluran otomatis dari koordinat node (Auto-Length), folder bantuan. |
| Map Display Options | View > Map display | Ukuran node, lebar link, warna latar (Light/White/Dark), layer yang tampil. |
| Group Edit | Modify > Group edit | Selected atau All objects; centang parameter yang diubah. |
| Map Query | View > Query | Find Links/Nodes, properti, Above/Below/Equal to, nilai. |
| Find Object | Edit > Find Object | Jenis (Node/Link/Subcatchment) dan nama; peta pindah ke objek. |
| Map Dimensions | View > Dimensions | Empat koordinat kotak tampilan. |
| Auto-design | Drainage > Auto-design | Kemiringan minimum, maksimum, terjunan tunggal maks, riser maks per tangga, jarak maks bak kontrol, radius sambung ujung buntu, d/D maks, kecepatan maks, dua kotak centang opsi. |
| Catchment outlets | Drainage > Catchment outlets | Batas jarak catchment ke saluran; tabel catchment, node outlet, tipe, luas. |
| Catchment discharge points | Drainage > Split flow | Tujuan beserta persentase tiap arah; tombol Split 50/50. |
| Reservoir water balance | Drainage > Reservoir report | Volume, inflow, outflow tiap reservoir; simpan CSV. |
| Manage components | Drainage > Manage components | Tabel komponen desain beserta volume beton, galian, urugan, bekisting; Add/Edit/Delete/Auto-design/Export CSV. |
| Import CAD | Insert > CAD (DXF) | Tabel peran layer, satuan gambar, toleransi, penampang default, % impervious, lebar jalan, parameter reservoir. |
| Backdrop (Add, Manager, Place, Calibrate, Layers) | Insert / View > Backdrop | File, halaman PDF, dpi, skala plot, satuan; daftar, tampil/sembunyi, kunci; skala, rotasi, offset; dua titik kalibrasi; pilihan layer. |
| Road design | Insert > Road design | Tabel strip kanan dan kiri, pratinjau penampang, From CAD (DXF), From PDF, Save section, Apply to road, New road, Edit road widths, Delete road. |
| Road form (jalan baru atau edit lebar) | Drainage > Road centreline / Edit road widths | Nama, elevasi as awal dan akhir, mulai dari section tertentu, "Left = right", lebar tiap jenis strip kiri dan kanan. |
| Family Manager | Insert > Family Manager | Tipe Road, Channel, Raise; New, Delete, Save type, Apply to selection, Road designer. |
| Section callout | Manage > Section callout | Jalan, station, Channel detail. |
| Family schedule | Manage > Family schedule | Tabel saluran dengan tipe, phase, ukuran, kelas ROW, clash; sort, filter, CSV. |
| Color by parameter | Manage > Color by parameter | Parameter pewarna, filter nilai, Phase, Reset colors. |
| Quantities | Analyze > Volumes / top of ditch | Tebal dinding, dasar, atap, lean concrete, ruang kerja; tabel per saluran; Apply top; CSV. |
| Top flat / sloped | Analyze > Top elevation | Tabel puncak untuk jalan datar dan miring; Apply; CSV. |
| Precast fit | Analyze > Precast fit add / cut | Lebar saluran maks, saluran per jalan maks, tinggi dinding maks; tabel unit, ADD, CUT; Auto-size; CSV. |
| Scenario manager | Analyze > Scenario manager | Simpan skenario, jalankan semua, bandingkan hasil. |
| Calibration | Analyze > Calibration | Muat data observasi, pengali parameter, metrik NSE / RMSE / PBIAS / R² / KGE, Apply / Reset. |
| DEM | Insert > Ground from DEM | File DEM, layer DXF, mode load (3D saja atau 3D + elevasi node), hapus terrain. |
| Time Series / Scatter / Profile | Report > Graph, Analyze | Pilihan objek dan variabel (sampai 12 objek pada Time Series); node awal dan akhir pada Profile. |
| Export Animation | Animate > Animation GIF / MP4 | Source, frame awal dan akhir, sub-step, fps, lebar piksel, format. |
| Export scaled DXF | File > Export > Map as DXF | Skala plot, satuan, tebal dinding. |
| Configure Tools | Tools > Configure Tools | Menu teks dan perintah alat luar. |


# 6. Editor CAD: semua perintah

Tab **Drawing** adalah editor 2D bergaya AutoCAD yang terhubung dengan model SWMM. Perintah bisa dipanggil dari tombol ribbon tab Draw atau diketik di baris perintah (huruf besar atau kecil sama saja). Spasi atau Enter mengulang perintah terakhir; Esc membatalkan. Prompt di bawah mengikuti gaya AutoCAD: opsi di dalam [ ] diketik huruf kapitalnya, nilai bawaan di dalam < >.

Tombol status di bawah kanvas: SNAP F9, GRID F7, ORTHO F8, POLAR F10, OSNAP F3, DYN F12, LWT.

Total **99 perintah**, dikelompokkan per kategori.


## 6.1 Draw

| Perintah | Alias | Fungsi dan opsi | Prompt |
|---|---|---|---|
| `ARC` | A | Busur dengan beberapa cara: 3 titik, start-center-end, start-center-angle, start-center-length of chord, start-end-angle, start-end-radius, start-end-direction (arah singgung), dan kelanjutan dari objek sebelumnya. | Specify center point of arc: \| Specify start point of arc: \| Specify included angle: \| Specify length of chord: \| Specify end point of arc: \| Specify radius of arc: \| Specify tangent direction for the start point of arc: |
| `BLOCK` | B | Buat block dari objek terpilih: nama block, titik dasar penyisipan, lalu pilih objek (objek asli diganti satu insert block). | Enter block name: \| Specify insertion base point: |
| `BOUNDARY` | BO | Buat polyline tertutup dari area yang dibatasi objek: klik titik di dalam area (Advanced options tersedia). | Specify internal point or [Advanced options]: |
| `CIRCLE` | C | Lingkaran: pusat + radius (atau Diameter), 2P (dua ujung diameter), 3P (tiga titik), Ttr (dua singgung + radius). | Specify first point on circle: \| Specify second point on circle: \| Specify third point on circle: \| Specify first end point of circle's diameter: \| Specify second end point of circle's diameter: \| Specify point on object for first tangent of circle: \| Specify point on object for second tangent of circle: \| Specify radius of circle: |
| `DIVIDE` | DIV | Pasang titik penanda pembagi sama panjang pada objek terpilih: pilih objek lalu jumlah segmen. | Select object to divide: \| Enter the number of segments: |
| `DONUT` | DO | Donat: diameter dalam, diameter luar, lalu klik pusat (bisa berulang); diameter dalam 0 = lingkaran terisi. | Specify inside diameter of donut: \| Specify outside diameter of donut: \| Specify center of donut or &lt;exit&gt;: |
| `ELLIPSE` | EL | Elips: titik ujung sumbu pertama, titik ujung sumbu kedua, lalu jarak ke sumbu lain; atau berbasis titik pusat. | Specify center of ellipse: \| Specify endpoint of axis: \| Specify other endpoint of axis: \| Specify distance to other axis: |
| `HATCH` | BHATCH, GRADIENT, H | Arsiran: klik titik di dalam area (Pick internal point), atau Select objects, atau seTtings untuk pola/skala/sudut. Mendukung pola solid dan gradient. | Pick internal point or [Select objects/seTtings]: \| Select objects: |
| `INSERT` | DDINSERT, I | Sisipkan block: pilih nama block, titik penyisipan atau opsi Scale / Rotate, lalu faktor skala dan sudut rotasi. | Specify insertion point or [Scale/Rotate]: \| Specify scale factor &lt;%g&gt;: \| Specify rotation angle &lt;0&gt;: |
| `LINE` | L | Gambar garis lurus: klik titik pertama, lalu titik-titik berikutnya (tiap segmen satu LINE). Enter atau Esc mengakhiri; tersedia opsi Undo dan Close seperti AutoCAD. | Specify first point: |
| `MEASURE` | ME | Pasang titik penanda pada interval panjang tetap sepanjang objek: pilih objek lalu panjang segmen. | Select object to measure: \| Specify length of segment: |
| `PLINE` | PL | Polyline (LWPOLYLINE): titik awal, lalu segmen lurus. Opsi Arc (segmen busur), Close, Halfwidth/Width (lebar awal dan akhir), Length, Undo. | Specify start point: \| Specify starting width: \| Specify ending width: \| Specify length of line: |
| `POINT` | PO | Titik (POINT) tunggal pada lokasi yang diklik. | Specify a point: |
| `POLYGON` | POL | Poligon beraturan: jumlah sisi, lalu titik tengah dengan opsi Inscribed in circle / Circumscribed about circle + radius, atau Edge (dua titik ujung sisi). | Specify first endpoint of edge: \| Specify second endpoint of edge: \| Enter an option [Inscribed in circle/Circumscribed about circle] \| Specify radius of circle: |
| `RAY` | - | Garis semi-tak-hingga: titik awal lalu titik yang dilewati. | Specify start point: \| Specify through point: |
| `RECTANG` | REC, RECTANGLE | Persegi panjang dari dua sudut berlawanan. Opsi Chamfer, Fillet, Width (tebal garis), dan Dimensions (panjang dan lebar). | Specify fillet radius for rectangles: \| Specify first chamfer distance: \| Specify second chamfer distance: \| Specify line width for rectangles: \| Specify length for rectangles: \| Specify width for rectangles: \| Specify other corner point or [Dimensions]: |
| `SPLINE` | SPL | Spline: klik titik-titik kontrol/lewatan; Enter menutup input. | Specify first point: |
| `XLINE` | XL | Garis konstruksi tak hingga. Opsi: titik lewat, sudut (derajat), bisector (titik sudut + titik awal + titik akhir sudut), offset (jarak + pilih garis + sisi), horizontal/vertikal. | Specify through point: \| Enter angle of xline (0) in degrees: \| Specify angle vertex point: \| Specify angle start point: \| Specify angle end point: \| Specify offset distance: \| Select a line object: \| Specify side to offset: |

## 6.2 Annotation

| Perintah | Alias | Fungsi dan opsi | Prompt |
|---|---|---|---|
| `DIMALIGNED` | DAL, DIMALI | Dimensi sejajar mengikuti garis antar dua titik (atau objek). | Specify first extension line origin or &lt;select object&gt;: \| Select object to dimension: \| Specify second extension line origin: \| Specify dimension line location: |
| `DIMANGULAR` | DAN, DIMANG | Dimensi sudut: dua garis, busur, lingkaran, atau tiga titik (titik sudut dan dua ujung), lalu lokasi busur dimensi. | Select arc, circle, line, or &lt;specify vertex&gt;: \| Specify angle vertex: \| Specify first angle endpoint: \| Specify second angle endpoint: \| Specify dimension arc line location: \| Select second line: |
| `DIMBASELINE` | DBA | Dimensi baseline: dimensi bertingkat dari garis ekstensi pertama yang sama. | Specify a second extension line origin or [Undo/Select] &lt;Select&gt;: |
| `DIMCONTINUE` | DCO | Lanjutkan rantai dimensi dari dimensi sebelumnya: tiap klik titik ekstensi kedua menambah satu dimensi (Undo / Select). | Specify a second extension line origin or [Undo/Select] &lt;Select&gt;: |
| `DIMDIAMETER` | DDI, DIMDIA | Dimensi diameter busur atau lingkaran. | Select arc or circle: \| Specify dimension line location: |
| `DIMLINEAR` | DIMLIN, DLI | Dimensi linear horizontal/vertikal: dua titik asal garis ekstensi (atau pilih objek), lalu lokasi garis dimensi; opsi Mtext, Text, Angle, Horizontal, Vertical, Rotated. | Specify first extension line origin or &lt;select object&gt;: \| Select object to dimension: \| Specify second extension line origin: \| Specify dimension line location or [Mtext/Text/Angle/Horizontal/Vertical/Rotated]: \| Specify angle of dimension line: \| Enter dimension text &lt;&gt;: |
| `DIMRADIUS` | DIMRAD, DRA | Dimensi radius busur atau lingkaran. | Select arc or circle: \| Specify dimension line location: |
| `DIMSTYLE` | D, DDIM | Dialog gaya dimensi (tinggi teks, panah, dan lain-lain). | - |
| `LEADER` | LE, MLD, MLEADER, QLEADER | Leader (garis penunjuk + teks): klik titik pertama lalu titik-titik berikutnya, kemudian isi teks. | Specify first leader point: \| Specify next point: |
| `MTEXT` | MT, T | Teks multi-baris: dua sudut kotak teks, opsi Height / Rotation / Width, lalu editor isi teks. | Specify first corner: \| Specify opposite corner or [Height/Rotation/Width]: \| Specify height &lt;%g&gt;: |
| `TEXT` | DT, DTEXT | Teks satu baris: titik awal (opsi Justify / Style), tinggi teks, sudut rotasi, lalu isi teks. | Specify start point of text or [Justify/Style]: \| Specify height &lt;%g&gt;: \| Specify rotation angle of text &lt;0&gt;: \| Enter text: |
| `TEXTEDIT` | DDEDIT, ED | Edit isi teks atau dimensi yang sudah ada: pilih objek anotasi. | Select an annotation object: |

## 6.3 Modify

| Perintah | Alias | Fungsi dan opsi | Prompt |
|---|---|---|---|
| `ALIGN` | AL | Sejajarkan objek terhadap objek lain dengan satu atau dua pasang titik sumber dan tujuan; untuk dua pasang ada pilihan Scale objects (Yes/No). | Specify first source point: \| Specify first destination point: \| Specify second source point: \| Specify second destination point: |
| `ARRAY` | AR, ARRAYPOLAR, ARRAYRECT | Susunan: Rectangular (jumlah baris, kolom, jarak antar baris dan kolom) atau Polar (titik pusat, jumlah item, sudut isi, rotasi item). | Enter array type [Rectangular/Polar] &lt;Rectangular&gt;: \| Specify center point of array: \| Enter number of items in array &lt;6&gt;: \| Enter the number of rows &lt;3&gt;: \| Enter the number of columns &lt;4&gt;: \| Specify the distance between rows: \| Specify the distance between columns: |
| `BREAK` | BR | Putus objek: pilih objek lalu titik pertama dan kedua (opsi First point untuk mengganti titik pertama); lingkaran harus dipilih dengan dua titik berbeda. | Select object: \| Specify second break point or [First point]: \| Specify first break point: \| Specify second break point: |
| `BREAKATPOINT` | - | Putus objek di satu titik menjadi dua bagian tanpa celah. | Select object: \| Specify break point: |
| `CHAMFER` | CHA | Chamfer (potongan sudut) antara dua garis atau polyline: Distance (D1, D2), Polyline, Trim / No trim, Multiple. | Select first line or [Polyline/Distance/Trim/Multiple] (D1=%g,D2=%g): \| Specify first chamfer distance &lt;%g&gt;: \| Specify second chamfer distance &lt;%g&gt;: \| Enter Trim mode option [Trim/No trim] &lt;Trim&gt;: \| Select 2D polyline: \| Select second line or shift-select to apply corner: |
| `COPY` | CO, CP | Salin objek terpilih: titik dasar lalu titik kedua (bisa berulang), opsi Displacement, Array (salin berderet), Exit, Undo. | Specify base point or [Displacement]: \| Specify displacement &lt;0,0&gt;: \| Specify second point or [Array/Exit/Undo] &lt;Exit&gt;: |
| `ERASE` | DEL, E | Hapus objek terpilih. Setara tombol Delete di kanvas CAD. | - |
| `EXPLODE` | X | Pecah polyline, block, atau dimensi menjadi objek penyusunnya. | - |
| `EXTEND` | EX | Perpanjang objek sampai tepi batas: pilih batas (Enter = semua), lalu klik objek; Shift+klik memotong. | Select boundary edges ... Select objects or &lt;select all&gt;: \| Select object to extend or shift-select to trim: |
| `FILLET` | F | Tikungan bulat antara dua objek atau seluruh sudut polyline (opsi Polyline), dengan Radius, Trim / No trim, dan Multiple. Shift+klik objek kedua = sudut tajam. | Select first object or [Polyline/Radius/Trim/Multiple] (R=%g): \| Specify fillet radius &lt;%g&gt;: \| Enter Trim mode option [Trim/No trim] &lt;Trim&gt;: \| Select 2D polyline: \| Select second object or shift-select to apply corner: |
| `JOIN` | J | Gabung beberapa garis, busur, atau polyline yang bersambung menjadi satu polyline: pilih objek sumber. | Select source object or objects to join: |
| `LENGTHEN` | LEN | Ubah panjang garis atau busur: opsi DElta (selisih panjang), Percent (persen panjang), Total (panjang akhir), atau drag. | Select an object or [DElta/Percent/Total]: \| Enter delta length &lt;0&gt;: \| Enter percentage length &lt;100&gt;: \| Specify total length: \| Select an object to change or [Undo]: |
| `MATCHPROP` | MA | Salin properti (layer, warna, linetype, lineweight, dll.) dari objek sumber ke objek tujuan; opsi Settings mengatur properti yang disalin. | Select source object: \| Select destination object(s) or [Settings]: |
| `MIRROR` | MI | Cerminkan objek terpilih: dua titik garis cermin, lalu pilih hapus atau pertahankan objek asli. | Specify first point of mirror line: \| Specify second point of mirror line: |
| `MOVE` | M | Pindahkan objek terpilih: titik dasar lalu titik tujuan, atau opsi Displacement (masukkan vektor). | Specify base point or [Displacement]: \| Specify displacement &lt;0,0&gt;: \| Specify second point or &lt;use first point as displacement&gt;: |
| `OFFSET` | O | Offset objek sejajar pada jarak tertentu (atau opsi Through titik lewat, Erase objek asli, Layer), mendukung Multiple dan Undo. Dipakai untuk membuat garis paralel sisi jalan. | Specify offset distance or [Through/Erase/Layer] &lt;Through&gt;: \| Specify offset distance or [Through/Erase] &lt;%g&gt;: \| Select object to offset or [Exit/Undo] &lt;Exit&gt;: \| Specify through point or [Exit/Multiple/Undo] &lt;Exit&gt;: \| Specify point on side to offset or [Exit/Multiple/Undo] &lt;Exit&gt;: |
| `OVERKILL` | - | Hapus objek ganda atau tumpang tindih (delete duplicates). | - |
| `PEDIT` | PE | Edit polyline: pilih polyline (opsi Multiple); lalu opsi seperti Join (gabung objek), Width (lebar seragam), dan lainnya yang ditampilkan di command line. | Select polyline or [Multiple]: \| Enter an option [%s]: \| Specify new width for all segments: \| Select objects to join: |
| `ROTATE` | RO | Putar objek terpilih: titik dasar, lalu sudut. Opsi Copy (putar salinan) dan Reference (sudut acuan lama lalu sudut baru). | Specify base point: \| Specify rotation angle or [Copy/Reference]: \| Specify the reference angle &lt;0&gt;: \| Specify the new angle: |
| `SCALE` | SC | Ubah skala objek terpilih: titik dasar, lalu faktor skala. Opsi Copy dan Reference (panjang acuan lama lalu panjang baru). | Specify base point: \| Specify scale factor or [Copy/Reference]: \| Specify reference length &lt;1&gt;: \| Specify new length: |
| `STRETCH` | S | Regangkan objek: pilih dengan crossing-window (drag kanan ke kiri), lalu titik dasar dan titik tujuan atau Displacement. | Select objects to stretch by crossing-window (right-to-left drag): \| Select objects: \| Specify base point or [Displacement]: \| Specify second point or &lt;use first point as displacement&gt;: |
| `TRIM` | TR | Potong objek pada tepi pemotong: pilih tepi pemotong (Enter = semua objek), lalu klik bagian yang dipotong; Shift+klik memperpanjang. | Select cutting edges ... Select objects or &lt;select all&gt;: \| Select object to trim or shift-select to extend: |

## 6.4 Utility

| Perintah | Alias | Fungsi dan opsi | Prompt |
|---|---|---|---|
| `COPYCLIP` | - | Salin objek terpilih ke clipboard CAD. | - |
| `CUTCLIP` | - | Potong objek terpilih ke clipboard CAD. | - |
| `PASTECLIP` | - | Tempel isi clipboard CAD pada titik yang diklik. | Specify insertion point: |
| `PURGE` | PU | Buang definisi yang tidak terpakai (layer, block, dan lainnya). | - |
| `REDO` | - | Ulangi yang dibatalkan. | - |
| `UNDO` | U | Batalkan perintah gambar terakhir. | - |

## 6.5 Select

| Perintah | Alias | Fungsi dan opsi | Prompt |
|---|---|---|---|
| `SELECTALL` | - | Pilih semua objek. | - |

## 6.6 Inquiry

| Perintah | Alias | Fungsi dan opsi | Prompt |
|---|---|---|---|
| `AREA` | AA | Hitung luas: klik titik-titik sudut (total ditampilkan saat Enter) atau opsi Object. | Specify first corner point or [Object]: \| Select objects: \| Specify next corner point or &lt;total&gt;: |
| `DIST` | DI | Ukur jarak antara dua titik (jarak, sudut, dan delta ditampilkan di command line). | Specify first point: \| Specify second point: |
| `ID` | - | Tampilkan koordinat titik yang diklik. | Specify point: |
| `LIST` | LI, LS | Tampilkan data lengkap objek terpilih di command line. | - |

## 6.7 View

| Perintah | Alias | Fungsi dan opsi | Prompt |
|---|---|---|---|
| `PAN` | P | Geser tampilan: titik dasar lalu titik kedua; atau tahan tombol tengah mouse. | Specify base point or displacement: \| Specify second point: |
| `REGEN` | R, RE, REDRAW | Gambar ulang kanvas. | - |
| `ZOOM` | Z | Zoom: window (dua sudut), faktor skala (nX), All, Center, Extents, Previous, Scale, Object. | Specify corner of window, enter a scale factor (nX), or [All/Center/Extents/Previous/Scale/Window/Object]: \| Specify center point: \| Enter magnification or height &lt;%g&gt;: \| Enter a scale factor (nX or nXP): \| Specify first corner: \| Specify opposite corner: |

## 6.8 Layer

| Perintah | Alias | Fungsi dan opsi | Prompt |
|---|---|---|---|
| `LAYDEL` | - | Hapus layer beserta isinya: klik objek yang ada di layer itu. | Select object on the layer to delete: |
| `LAYER` | LA, LAYERP | Layer Properties Manager: tambah, hapus, ubah nama, warna, linetype, lineweight, on/off, freeze, lock, dan current. | - |
| `LAYFRZ` | - | Bekukan (freeze) layer dari objek yang dipilih. | - |
| `LAYISO` | - | Isolasi layer: hanya layer objek terpilih yang tetap menyala. | Select objects on the layers to be isolated: |
| `LAYLCK` | - | Kunci (lock) layer dari objek yang dipilih. | - |
| `LAYMCUR` | LAYCUR | Jadikan layer sebuah objek sebagai layer aktif (current): klik objeknya. | Select object whose layer will become current: |
| `LAYOFF` | - | Matikan (off) layer dari objek yang dipilih. | - |
| `LAYON` | - | Nyalakan semua layer. | - |
| `LAYTHW` | - | Cairkan (thaw) semua layer. | - |
| `LAYULK` | - | Buka kunci semua layer. | - |
| `LAYUNISO` | - | Batalkan isolasi layer. | - |

## 6.9 Properties

| Perintah | Alias | Fungsi dan opsi | Prompt |
|---|---|---|---|
| `COLOR` | COL | Atur warna aktif untuk objek baru (ByLayer / ByBlock / indeks warna). | - |
| `LINETYPE` | LT | Atur linetype aktif untuk objek baru. | - |
| `LTSCALE` | LTS | Atur faktor skala linetype global. | Enter new linetype scale factor &lt;%g&gt;: |
| `LWEIGHT` | LW | Atur lineweight aktif, dalam 1/100 mm (-1 = ByLayer). | Enter lineweight in 1/100 mm (-1 = ByLayer) &lt;%d&gt;: |
| `PROPERTIES` | CH, MO, PR, PROPS | Dialog properti objek terpilih (layer, warna, linetype, lineweight, geometri). | - |

## 6.10 File

| Perintah | Alias | Fungsi dan opsi | Prompt |
|---|---|---|---|
| `NEW` | QNEW | Mulai gambar baru. | - |
| `OPEN` | - | Buka file DXF. | - |
| `PLOT` | EXP, EXPORT, PRINT | Cetak atau ekspor ke PDF/PNG (skala dan kertas diatur di dialog). | - |
| `QSAVE` | SAVE | Simpan gambar (ke file yang sudah dipilih). | - |
| `SAVEAS` | - | Simpan gambar dengan nama baru. | - |

## 6.11 Settings

| Perintah | Alias | Fungsi dan opsi | Prompt |
|---|---|---|---|
| `DSETTINGS` | DDOSNAP, DS, OSETTINGS, SE | Drafting Settings: pilihan object snap (endpoint, midpoint, center, intersection, perpendicular, tangent, nearest, quadrant, node, insertion), polar tracking, dan snap/grid. | - |
| `DYN` | - | Dynamic input: isian panjang dan sudut langsung di dekat kursor (F12). | - |
| `GRID` | GR | Tampilkan atau sembunyikan grid (F7). | - |
| `HELP` | ? | Tampilkan daftar semua perintah per kategori beserta aliasnya di command line. | - |
| `LWDISPLAY` | LWT | Tampilkan atau sembunyikan ketebalan garis (tombol LWT di status bar). | - |
| `ORTHO` | - | Kunci gerak kursor ke horizontal/vertikal (F8). | - |
| `OSNAP` | OS | Nyalakan atau matikan object snap (F3). Klik kanan tombol OSNAP di status bar membuka Drafting Settings. | - |
| `POLAR` | - | Polar tracking: kursor menempel ke sudut kelipatan tertentu (F10). | - |
| `SNAP` | SN | Nyalakan atau matikan snap grid (F9). | - |

## 6.12 SWMM

| Perintah | Alias | Fungsi dan opsi | Prompt |
|---|---|---|---|
| `BACKDROP` | SWMMBACKDROP | Pakai gambar ini sebagai latar berskala di bawah jaringan di peta 2D. | - |
| `FROMMODEL` | - | Salin geometri jaringan SWMM yang sedang terbuka (node, saluran, catchment) ke gambar pada layer SWMM_LINK / SWMM_NODE / SWMM_TEXT. | - |
| `TOMODEL` | - | Kirim gambar ini sebagai input SWMM: dialog peran layer lalu impor jadi model (seperti Insert &gt; CAD (DXF)). | - |

Catatan CAD: kanvas ini bekerja pada model gambar sendiri (bisa membuka dan menyimpan DXF). Perintah SWMM (`FROMMODEL`, `TOMODEL`, `BACKDROP`) menghubungkannya dengan model. Alat yang ada di AutoCAD tetapi tidak ada di daftar ini (misalnya 3D solid, xref, dan lisp) tidak tersedia.


# 7. Alur kerja langkah demi langkah

## 7.1 Dari DXF ke model terhitung

1. Insert > CAD (DXF), pilih file. Periksa tabel peran layer (tebakan otomatis dari nama layer); ubah yang salah, abaikan layer yang tidak perlu.
2. Isi satuan gambar, toleransi snap, penampang default, % impervious. Centang *Replace the open network* bila mengganti model yang terbuka.
3. Drainage > Catchment outlets atau Link catchment untuk menghubungkan catchment ke saluran.
4. Drainage > Rainfall dan Analyze > Options, lalu F5.
5. Analyze > Check model untuk daftar masalah desain.

## 7.2 Menggambar jaringan dari nol

1. File > New. Atur Drainage > Defaults.
2. Pasang latar (Insert > Add backdrop) bila ada gambar acuan; kalibrasi dengan 2 titik.
3. Drainage > + Junction dan + Outfall, lalu + Channel menyambungkan node. Esc atau klik kanan menyelesaikan.
4. + Catchment untuk poligon daerah tangkapan, Link catchment untuk menunjuk titik masuk airnya.
5. Drainage > Design inverts untuk menurunkan invert dari outfall ke hulu.

## 7.3 Membuat, mengedit, dan menghapus jalan (ROW)

1. Drainage > Road centreline. Klik titik-titik as, Enter untuk selesai.
2. Di form lebar: isi median, jalan, kanstin, trotoar, taman, strip saluran, utility/slope untuk sisi kiri dan kanan (centang "Left = right" bila simetris); isi elevasi as awal dan akhir. Bisa mulai dari section yang sudah ada lewat "Start from section".
3. Jalan tergambar sebesar ROW-nya dan punya section bernama `<nama jalan> ROW`.
4. Ubah lebar kapan saja: Drainage > Edit road widths. Hapus utility dengan mengisi 0.
5. Hapus jalan: Drainage > Delete road, atau alat Delete lalu klik strip jalan.
6. Simpan lewat File > Export > Road data (.road.json); muat lagi lewat File > Open road data.
7. Atau impor as dari DXF atau daftar XY lewat Insert > Road design > New road.

Pada tiap jalan, tabel kelas ROW (misalnya 60, 50, 32, 23) membawa lebar strip bawaan; Family Manager memungkinkan membuat tipe ROW sendiri.

## 7.4 Menentukan ukuran saluran

1. Jalankan simulasi.
2. Analyze > Precast fit add / cut: atur batas lebar dan tinggi, lalu Auto-size units from last run. Untuk saluran yang tidak cukup, pakai beberapa laras paralel sampai Q/Qfull aman.
3. Atau Drainage > Auto-design untuk penyesuaian slope, terjunan, tangga, dan bak kontrol sekaligus.
4. Jalankan lagi dan periksa panel Problems sampai tidak ada banjir dan OVER.
5. Bila banjir bertahan pada saluran berslope nol atau berlawanan arah, perbaiki elevasi; penampang lebih besar tidak menolong.

## 7.5 Puncak dinding dan kuantitas

1. Properties saluran > Auto top from road / ground: pilih Reference dan Top above reference. Apply FLAT-road top atau Apply SLOPED-road top.
2. Analyze > Top elevation flat / sloped untuk tabel semua saluran dan Apply ke semua.
3. Analyze > Volumes / top of ditch untuk beton dinding, dasar, lean concrete, galian, urugan, bekisting; Export CSV.
4. BIM > Concrete take-off untuk beton, joint, bekisting, tulangan, dan bedding per saluran plus bak.

## 7.6 Gambar dan dokumen

- **Peta berskala**: File > Export > Map as DXF.
- **Profil memanjang**: BIM > Profile sheet (PDF + DXF + CSV) dari node terpilih sampai outfall.
- **Potongan melintang**: Manage > Section callout.
- **Animasi**: Animate > Animation GIF / MP4.
- **Model 3D untuk BIM**: BIM > IFC4 model dan STEP solids.

## 7.7 Skenario dan kalibrasi

1. Analyze > Scenario manager: simpan versi model sebagai skenario, jalankan semuanya, bandingkan debit puncak, banjir, kapasitas, dan beton (hijau lebih baik, merah lebih buruk).
2. Analyze > Calibration: muat deret observasi CSV, pilih elemen, atur pengali parameter, Run, baca NSE, RMSE, PBIAS, R², KGE; Apply to model bila cocok.

## 7.8 Mewarnai dan memilah dengan parameter

Manage > Color by parameter mewarnai saluran menurut tipe Channel, tipe Raise, Phase, ukuran, lebar, tinggi, kelas ROW, jalan, atau clash. Centang nilai untuk menyaring. Manage > Family schedule menampilkan tabel yang sama dan bisa disimpan CSV.

## 7.9 Bekerja dengan paket proyek

Manage > Package project mengemas model, data jalan, dan latar menjadi satu zip untuk dikirim; Manage > Open package membukanya di folder baru.


# 8. Format file

| File | Isi |
|---|---|
| `.inp` | Model SWMM standar. Koordinat, penampang, invert, hujan, opsi. Bisa dibuka juga di EPA SWMM. |
| `.road.json` | Data jalan: as, profil, section (ROW), placement saluran, daftar section khusus. Disimpan lewat File > Export > Road data. |
| `.site.json` | Geometri tambahan yang tidak punya tempat di format .inp (poligon reservoir). Disimpan berdampingan dengan .inp. |
| `.swmmpkg.zip` | Paket proyek (Manage > Package project): model, data jalan, latar, dan opsional hasil .rpt/.out. |
| `.rpt` / `.out` | Laporan dan hasil biner dari run SWMM. |
| `.dxf` | Impor (jaringan, latar, DEM, section jalan) dan ekspor (peta berskala, sheet profil). |
| `.ifc` | Ekspor IFC4 dan pembacaan balik parameter. |
| `.step` | Solid 3D precast berwarna. |
| `.csv` | Jadwal, kuantitas, daftar masalah, hasil kalibrasi, komponen desain. |
| `.png`, `.gif`, `.mp4`, `.pdf` | Gambar peta, animasi, dan profil/penampang. |

Catatan: file asli tidak ditimpa oleh MCP tool `save_model` (default menyimpan sebagai `<nama>_design.inp`).


# 9. MCP tools

SWMM Studio juga menyediakan server MCP agar asisten AI atau skrip bisa mengendalikan model tanpa antarmuka. Setelah model diubah dari luar, di GUI gunakan File > Reload .inp from disk.

| Tool | Fungsi |
|---|---|
| open_model | Buka .inp (path absolut); .site.json dan .road.json ikut dimuat bila ada. |
| model_summary | Jumlah objek, routing, satuan, penampang yang dipakai. |
| list_conduits | Daftar saluran (from/to, panjang, slope, penampang), plus Qmax, V, Q/Qpenuh bila sudah run; opsi `only_problem`. |
| run_simulation | Jalankan SWMM; keluar continuity error, jumlah warning, node banjir, 10 saluran paling terbebani. |
| check_model | Saluran datar atau negatif, node dangkal, node terputus, banjir, kapasitas kurang, kecepatan di luar 0,6 sampai 3 m/s. |
| set_section | Ubah penampang (daftar nama atau "ALL"): shape, tinggi, lebar, talud. |
| set_invert | Ubah invert satu node. |
| set_design_storm | Ganti hujan dengan hyetograph segitiga (total mm, durasi, posisi puncak). |
| auto_size | Ukur ulang saluran persegi iteratif (Manning, ukuran standar); saluran slope datar atau negatif tidak diubah. |
| design_network | Desain lengkap: sambung ujung buntu, outlet reservoir, naikkan dasar datar, terjunan, tangga, ukur penampang. |
| export_cad_sheet | Gambar CAD saluran terskala berikut bak kontrol, IL, panjang, kemiringan, arah aliran. |
| export_row_sheet | Penampang semua kelas ROW dari as jalan masterplan plus CSV cek lebar saluran vs strip. |
| export_plan_inf | Gambar saluran mengikuti layout CAD saluran yang diberikan, plus penampang ROW. |
| check_cad_layout | Periksa celah, silang, garis dobel, node dempet di CAD layout; tulis CSV dan penanda DXF. |
| audit_model | Audit ujung buntu, reservoir, lebar ekstrem, slope datar, outfall di bawah pasang, plus hasil simulasi; tiap temuan ada saran. |
| scan_cad_layers | Pindai layer DXF dan tebak perannya. |
| import_cad | Impor DXF menjadi model (menggantikan model di memori). |
| export_dxf_scaled | Ekspor DXF saluran berskala. |
| save_model | Simpan model (default `<nama>_design.inp`). |


# 10. Batasan dan hal yang perlu diwaspadai

- **Tidak semua fitur sudah diuji di semua kondisi.** Rangkaian uji otomatis mencakup alur utama (model, UI, shortcut, undo, precast, kuantitas, section, road, skenario, kalibrasi), tetapi tidak mencakup: hapus jalan dengan tombol Delete pada jalan terpilih, toggle Chambers di 3D secara otomatis, build Windows (.exe), dan pembuatan paket lewat PyInstaller atau Rust.
- **Hapus jalan tidak masuk Undo**, karena data jalan disimpan terpisah dari .inp. Simpan .road.json sebelum menghapus.
- **Menghapus jalan tidak menghapus saluran** di model; yang dilepas hanya placement-nya.
- **Menghapus catchment** bisa membuat saluran hilir kehilangan inflow; periksa ulang hasil run dan ukur saluran lagi bila perlu.
- **Posisi saluran** di data jalan (`Placement.offset`) hanya metadata jarak dari as ke tepi dalam saluran. Posisi nyata saluran ada di koordinat node di .inp.
- **Tabel "muat / tidak muat"** pada fit strip masih memakai aturan strip template lama, bukan aturan jarak khusus dari tepi trotoar.
- **Kelas ROW**: lebar strip ROW 60, 50, 32, dan 23 diambil dari gambar masterplan; ROW 26 berupa asumsi. Bila gambar denah dan gambar potongan berbeda (terjadi pada ROW 50), aplikasi memakai nilai denah.
- **Elevasi dari label CAD** (invert dari teks IL) dipakai apa adanya. Bila label membuat saluran datar atau berlawanan arah, melebarkan penampang tidak menyelesaikan banjirnya; yang perlu diperiksa adalah elevasinya.
- **Delineasi DAS dari DEM tidak tersedia**; DEM dipakai untuk terrain 3D dan elevasi tanah node.
- **Daftar file terakhir** (File > Reopen) berubah-ubah mengikuti pemakaian dan tidak dibahas di sini.
- **Hasil simulasi hanya valid** untuk model dan hujan yang sedang dimuat; selalu jalankan ulang setelah mengedit.
