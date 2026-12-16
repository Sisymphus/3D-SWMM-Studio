# SWMM Studio — panduan lengkap (Bahasa Indonesia)

    pip install -r requirements.txt        # PySide6-Essentials + ezdxf
    python -m swmmstudio                   # lalu File > Impor CAD (Ctrl+I), coba contoh_kawasan.dxf

- `lib/` harus berisi swmm5 (libswmm5.so / swmm5.dll / libswmm5.dylib) hasil build source EPA SWMM.
  Linux/gcc: build dengan -DCMAKE_C_FLAGS="-U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0"
- F5 = jalankan simulasi.

## Impor CAD (DXF -> komponen)
Peran layer dipilih di dialog (ditebak dari nama layer):
| Peran | Geometri | Jadi |
|---|---|---|
| Saluran | LINE, LWPOLYLINE, POLYLINE, ARC, SPLINE | conduit (panjang = panjang lintasan) |
| Node | CIRCLE, POINT, INSERT (blok) | junction (outfall otomatis di ujung hilir) |
| Catchment | polyline tertutup | subcatchment (luas, polygon) |
| As jalan | polyline (3D = elevasi dari Z) | data jalan + penempatan saluran sejajar jalan |
| Teks elevasi | TEXT/MTEXT angka | invert (m) node terdekat (di dalam poligon reservoir = dasar reservoir) |
| Reservoir | polyline tertutup | node STORAGE (luas konstan = luas poligon) |
| Saluran masuk (inlet) | polyline yang ujungnya menyentuh reservoir | conduit masuk ke reservoir |
| Saluran keluar (outlet) | idem | conduit keluar, atau ORIFICE (pilihan di dialog) |
| Pelimpah (overflow) | idem | WEIR transversal (mercu = kedalaman − jagaan, lebar mercu diatur) |

Otomatis: snapping ujung (toleransi), T-junction dipecah, arah aliran dibalik agar menurun bila elevasi ada,
skala dari $INSUNITS. Yang tidak ada di CAD diisi asumsi (slope default, hujan placeholder) dan DILAPORKAN di
dialog hasil. CLI: `python -m swmmstudio.core.cad gambar.dxf keluaran.inp`.
DWG: simpan dulu sebagai DXF (SAVEAS), atau pasang ODA File Converter.
`make_sample_dxf.py` membuat DXF contoh (opsi --mm).

Data jalan: `<nama>.road.json` di samping `.inp` (otomatis dimuat).

## Ekspor DXF terskala (File > Ekspor DXF saluran terskala, Ctrl+E)
Saluran digambar selebar penampang sebenarnya (skala 1:1): dinding dalam, dinding luar (+tebal dinding), tepi dasar
untuk trapesium, pipa selebar diameter; reservoir sesuai luas, pelimpah selebar mercu, orifice berdiameter asli,
catchment, as+tepi jalan, label (nama, dimensi, panjang, slope, elevasi), arah aliran, dan lembar potongan tipikal.
Satuan gambar m / cm / mm (INSUNITS terisi), tinggi teks ikut skala cetak 1:N.
Layer: SAL_AS, SAL_DASAR, SAL_DALAM, SAL_LUAR, NODE, OUTFALL, RESERVOIR, PELIMPAH, ORIFICE, DAS, JALAN_AS,
JALAN_TEPI, ARAH_ALIRAN, TEKS, POTONGAN.  CLI: `python -m swmmstudio.core.dxf_export model.inp keluaran.dxf --unit mm --scale 500`
Poligon reservoir disimpan di `<nama>.site.json` (di samping .inp), karena .inp tidak punya tempat untuk geometri itu.

## Hubungkan ke Claude (MCP)

Chat di web tidak bisa menjangkau PC lu. Jalurnya: **MCP server lokal** (`swmmstudio/mcp_server.py`) + **Claude Desktop** (atau Claude Code).
Claude lalu bisa buka model, simulasi, cek masalah, ubah penampang/invert, ukur otomatis, ganti hujan rencana, impor CAD, dan ekspor DXF terskala.

1. `pip install -r requirements.txt` (sudah termasuk `mcp`), dan pastikan `lib/swmm5.dll` (Windows) hasil build sendiri ada.
2. Claude Desktop → menu Claude → Settings → Developer → **Edit Config**, tambahkan (path HARUS absolut):

```json
{
  "mcpServers": {
    "swmm-studio": {
      "command": "C:\\Python313\\python.exe",
      "args": ["-m", "swmmstudio.mcp_server"],
      "cwd": "C:\\path\\ke\\swmm_studio"
    }
  }
}
```
   Kalau `cwd` tidak dipakai klien, ganti `args` jadi `["C:\\path\\ke\\swmm_studio\\swmmstudio\\mcp_server.py"]`.
3. Tutup Claude Desktop total, buka lagi. Log: `%APPDATA%\Claude\logs\mcp-server-swmm-studio.log`.
4. Claude Code: `claude mcp add swmm-studio -- python -m swmmstudio.mcp_server` (jalankan dari folder proyek).

Edit dari Claude disimpan ke `<nama>_design.inp` (file asli tidak ditimpa). Di GUI: Buka file itu, atau Ctrl+R kalau file yang sama.
Tool: open_model, model_summary, list_conduits, run_simulation, check_model, set_section, set_invert, set_design_storm, auto_size, scan_cad_layers, import_cad, export_dxf_scaled, save_model.

## Penampang ROW (60/50/32/23)
`export_row_sheet` (MCP) / `row_sections.export_row_sheet`: as jalan `Jalan As 1` dipetakan ke kelas ROW lewat layer `ROW 60/50/32/23`
(salinan as, geser +30000 di Y). Template di `core/row_sections.py::TEMPLATES` (pembagian kanstin/paving/taman di dalam blok
1.8/3.0/1.5/1.5 m adalah ASUMSI; ROW 26 juga asumsi). Output: layer RD_* + gambar saluran + CSV cek lebar saluran vs strip.

## Gambar saluran mengikuti layout CAD saluran (`plan_inf.py`)
Layer `SALURAN U 80` di CAD saluran = muka luar saluran sisi jalan. Node SWMM menempel di garis ini; tiap link dipetakan ke jalur garis INF
(graf + jembatan celah <=30 m). Badan saluran menjauhi as jalan; link penyeberangan = garis lurus. Bentuk = union footprint, bak kontrol =
persegi di irisan strip. `export_plan_inf` (MCP) atau `plan_inf.export_plan(...)`.

## Cek input CAD
`cad_check.py` / MCP `check_cad_layout`: deteksi celah, silang tanpa titik, garis dobel, node tak di garis, node dempet, link tanpa garis.
Panduan menyiapkan file CAD: `PANDUAN_CAD_INPUT.md`.

`cad_check.snap_layout`: merapikan layout (ujung meleset <= 5 m disambung, T-sambung, noding silang dekat node, node tepat di garis);
dipakai otomatis oleh `plan_inf.export_plan(snap=True)`. Inlet reservoir digambar tegak lurus saluran yang disadap; node di dalam garis reservoir ditandai `stub_dalam`.

## Audit model (`core/model_audit.py`, tab "Cek model", MCP `audit_model`)
Pra/pasca simulasi: ujung buntu, reservoir tanpa outlet, inlet reservoir terlalu besar, lebar ekstrem, saluran pendek-lebar, lebar mengecil ke hilir,
slope datar/balik, terjunan besar, node di dalam poligon reservoir, outfall di bawah pasang, invert vs tanah, banjir, kapasitas kurang.
Inlet reservoir tidak ikut sizing saluran: `design.fixed_links` + `design.size_inlets` (dari debit, barrel paralel <= 3 m).
Tab juga bisa memeriksa file CAD layout (`cad_check`) tanpa membuat file.

## Tampilan 2D: skala, koordinat, snap, ukur (tab "Jaringan 2D")
- **Skala 1:N** (kotak isian/daftar + tombol Fit): 1 m dunia = 1000/N mm di layar menurut DPI layar; scale bar + skala tampil di pojok kiri bawah dan ikut berubah saat zoom roda mouse.
- **Koordinat kursor** (X, Y dunia, 3 desimal) di pojok kanan bawah dan status bar; **Ctrl+klik** menyalin "x,y" ke clipboard; kolom **Ke X,Y** memusatkan tampilan ke koordinat.
- **Snap** (F3 on/off): Node, Endpoint/vertex, Perpotongan, Titik tengah, Nearest — prioritas seperti AutoCAD, marker + tooltip; apertur 12 px.
- **Ukur jarak**: klik titik berurutan (ikut snap), tampil jarak per segmen, sudut, dan total; klik kanan/Esc selesai.
- Logika snap/skala ada di `core/snap.py` (tanpa Qt).

## Antarmuka ala Revit + BIM (IFC)
- **Ribbon** bertab (Modify, Drainage, Insert, Analyze, BIM, View, Manage), **Project Browser** (kiri), **Properties palette** (kanan, edit parameter node/saluran/reservoir langsung + Apply).
  Menu klasik ala EPA SWMM tetap ada: View → Classic menus.
- **Edit tanpa CAD**: + Junction/Outfall/Reservoir/Channel/Catchment, Move, Delete, Group Edit, Undo/Redo; New model (Ctrl+N).
- **Reservoir**: elevasi dasar, elevasi top rencana muka air (TWL), luas → kedalaman & volume dihitung otomatis.
- **BIM** (tab BIM; butuh `ifcopenshell`):
  - *IFC4 model*: junction→IfcDistributionChamberElement, outfall→IfcFlowTerminal, reservoir→IfcTank, saluran→IfcPipeSegment (profil U/hollow disapu 3D mengikuti invert), catchment→IfcGeographicElement; port tersambung; pset `SWMMStudio_*` berisi elevasi, ukuran, dan hasil simulasi; koordinat digeser dekat origin (IfcMapConversion).
  - *Read IFC parameters*: nilai pset yang diedit di BIM diterapkan balik ke model (bisa di-undo).
  - *IFC footprints*: outline elemen IFC arsitektur/struktur sebagai backdrop (snap aktif).
  - *JSON (Dynamo)* dan *Schedules (CSV)* untuk skrip Revit/Dynamo atau Excel.
  - Ini pertukaran file (IFC), bukan koneksi live ke Revit API.
- Build Windows: DLL resmi EPA SWMM 5.2.4 ada di `lib/` (swmm5.dll + vcomp140.dll), file bantuan EPA di `help/`.


## Tab Drawing (gambar ala AutoCAD)
- Buka tab **Drawing** atau tab ribbon **Draw**. Ketik perintah di command line (bawah): `L` = LINE, `PL` = PLINE, `C` = CIRCLE, `A` = ARC, `REC`, `POL`, `EL`, `H` = HATCH, `T` = MTEXT, `DLI` dimensi linear, dst.
  `Enter`/`Space` pada baris kosong = ulangi perintah terakhir, `Esc` = batal, klik kanan = menu.
- Input titik: klik, `x,y`, `@dx,dy`, `@jarak<sudut`, atau langsung ketik jarak (direct distance). Osnap: F3 (END, MID, CEN, INT, PER, TAN, QUA, NEA, NOD, INS); ketik `END`/`MID`/`INT` untuk override satu kali.
- F-key: F3 osnap, F7 grid, F8 ortho, F9 snap, F10 polar, F12 dynamic input. Ctrl+Z/Y undo/redo, Ctrl+C/X/V salin-potong-tempel, Delete = ERASE.
- Seleksi: klik, window (drag kiri→kanan, harus utuh di dalam), crossing (drag kanan→kiri, yang tersentuh), Shift = kurangi. Boleh pilih dulu baru perintah (noun-verb). Grip: klik objek → klik kotak biru → geser → klik.
- Modify: MOVE, COPY, ROTATE, SCALE, MIRROR, OFFSET, TRIM, EXTEND, FILLET, CHAMFER, STRETCH, ARRAY (rect/polar), BREAK, JOIN, EXPLODE, PEDIT, LENGTHEN, ALIGN, MATCHPROP, OVERKILL, PURGE.
- Layer: LAYER (dialog), LAYMCUR, LAYOFF, LAYFRZ, LAYLCK, LAYISO/LAYUNISO, LAYON/LAYTHW/LAYULK. Properti: PROPERTIES, COLOR, LINETYPE, LWEIGHT, LTSCALE.
- Hubungan ke SWMM: **FROMMODEL** (jaringan SWMM -> gambar, layer `SWMM_NODE/LINK/TEXT/CATCH`), **TOMODEL** (gambar -> input SWMM lewat dialog peran layer), **BACKDROP** (gambar jadi backdrop berskala).
- Simpan/buka: DXF (QSAVE/SAVEAS/OPEN). Cetak: PLOT -> PDF/PNG. Daftar lengkap perintah + batasan: [docs/DRAWING.md](DRAWING.md).


## Top saluran (U-ditch) terhadap jalan + volume pekerjaan
- Klik saluran -> palet Properties -> grup **Top of ditch (above road)**: pilih referensi (**Road surface** dari penempatan jalan, **Node rim**, atau **Absolute elevation**), isi **Top above reference** (lebihan di atas jalan, boleh negatif), lalu **Set wall height to this top**. Tinggi penampang otomatis dihitung agar bibir dinding = referensi + lebihan di kedua ujung (diambil yang terbesar); 3D ikut berubah. Aturan disimpan di `<model>.road.json`.
- Tanpa penempatan jalan, referensi "Road surface" jatuh ke rim node (ditampilkan di palet).
- **Analyze -> Volumes / top of ditch**: tabel beton, lantai kerja, galian, urugan, bekisting per saluran + total, bisa export CSV, dan bisa menerapkan satu aturan top ke semua saluran. Asumsi: dinding galian tegak, ruang kerja tetap tiap sisi, tebal dinding/dasar/lantai kerja bisa diubah. Ini kuantitas awal, bukan BQ final.


## Kualitas grafik 3D
Tab 3D sekarang memakai renderer OpenGL (shading halus, bayangan matahari, anti-aliasing, air transparan dengan highlight, garis tepi tajam). Pilih *Realistic (OpenGL)* atau *Fast (software)* di combo toolbar 3D. Kalau OpenGL tidak tersedia / error, otomatis pindah ke software. Checkbox *Shadows* dan *Edges* mengatur bayangan dan garis tepi. Env `SWMMSTUDIO_SOFT3D=1` memaksa software.

## Komponen desain: manual + otomatis
- Tab **Drainage → Structures (manual)**: **Control box** (bak kontrol, di node atau di saluran pada stasiun tertentu), **Drop** (terjunan), **Stepped channel** (tangga saluran: jumlah anak tangga x tinggi), **Culvert** (gorong-gorong + headwall), **Inlet / grating**. Bisa juga dari palet Properties (grup *Design components*) saat node/saluran dipilih.
- Terjunan, tangga, dan gorong-gorong langsung mengubah model SWMM (offset hilir / penampang tertutup). Bak kontrol dan inlet adalah data desain (3D, tabel, volume).
- **Manage components**: daftar semua komponen, edit, hapus, export CSV (tabel + volume beton/galian/urugan/bekisting). Volume komponen juga muncul di *Analyze → Volumes*.
- **Fungsi otomatis tetap ada**: *Auto-build from CAD* (import DXF jadi node/saluran/catchment) dan *Auto-design* (sambung node buntu, perbaiki slope, ukur penampang, terjunan/tangga, bak kontrol). Hasil auto-design dijadikan komponen biasa yang bisa lu ubah/hapus. Komponen manual dipertahankan; kalau auto-design mengatur ulang terjunan/tangga pada saluran yang sama, hasil otomatis yang menang (komponen manual itu dibuang dan dilaporkan).
- Semua perubahan ikut Undo/Redo dan disimpan di `<model>.road.json`. Volume = hitungan awal, bukan BQ final.

## Buangan catchment, reservoir, dan Undo/Redo

- **Buangan catchment tanpa saluran bantu.** `Drainage → Outlets & reservoir → Catchment outlets` (atau saat impor CAD, default aktif)
  menyisipkan junction bernama `CO_<catchment>` **tepat di saluran terdekat** (saluran dipecah jadi dua) lalu catchment membuang ke sana.
  Fungsinya menampung seluruh debit catchment itu. Catchment yang membuang langsung ke reservoir tetap memakai reservoir sebagai outlet.
- **Jenis node dibedakan** (disimpan di `[TAGS]` sebagai `ROLE_*`): belah ketupat hijau = buangan catchment, segitiga cyan = *outlet ke reservoir*,
  segitiga ungu = titik keluar reservoir, kotak merah = *outlet biasa* (outfall), kotak biru = reservoir.
- **Neraca reservoir.** Tombol `Reservoir report` (setelah simulasi): debit masuk, debit keluar, volume tampungan, dan kedalaman per waktu.
  Qmasuk dihitung dari neraca massa (Qmasuk = Qkeluar + dV/dt), jadi sudah termasuk catchment yang membuang langsung ke reservoir.
- **Undo/Redo.** Ctrl+Z, Ctrl+Y / Ctrl+Shift+Z; tiap aksi berlabel; `Edit → Undo history…` untuk mundur ke langkah mana pun. Termasuk impor CAD yang
  menimpa model. Tab Drawing (CAD 2D) punya undo sendiri.

## Peta hasil, shortcut, dan titik masuk catchment

- **Peta kapasitas / banjir** (`Analyze → Capacity / flooding`, otomatis nyala setelah Run): saluran hijau (< 80% debit penuh), kuning (80-100%), oranye (Q > Qfull),
  merah (node di ujungnya banjir). Node banjir diberi lingkaran merah "!". Panel **Problems** menampilkan daftar node banjir dan saluran yang tidak sanggup; klik dua kali untuk zoom.
- **Titik masuk catchment.** Tiap catchment punya titik hijau di tengahnya dengan panah ke node tempat air masuk jaringan. Klik dua kali titik itu (atau `Drainage → Connect catchment`)
  untuk memilih node / titik di saluran, dan **membagi debit** ke sampai empat arah dengan persen. Tiap bagian jadi sub-catchment sendiri (`<nama>`, `<nama>_B`, …).
- **Keyboard.** Ctrl+Z / Ctrl+Y, **Esc** = kembali ke Select (tekan lagi = batal pilih), semua tombol ribbon punya shortcut (lihat tooltip), dan **Ctrl+Shift+P** membuka daftar semua perintah.


## Link catchment (klik untuk menyambung)
Pilih alat **Link catchment** (tab Drainage atau Edit bar). Klik catchment (di dalam poligon atau titik hijaunya), lalu klik node atau titik di saluran tempat air masuk. Shift+klik menambah arah kedua (dibagi rata). Esc / klik kanan membatalkan. Untuk persentase sendiri pakai **Split flow…**.


## Bagi catchment, hujan di reservoir, dan neraca sumber air
- **Split catchment** (tab Drainage, tombol *Split catchment*, atau Shift+S): klik titik A lalu titik B; garis lurus A-B (diperpanjang) membelah catchment yang terkena jadi dua bagian. **Divide into N…** (Shift+D) membagi satu catchment jadi N bagian luas sama. Tiap bagian jadi catchment sendiri (`<nama>`, `<nama>_P2`, …) dengan luas sesuai poligonnya, lebar aliran sebanding luas, parameter lain sama. Arahkan tiap bagian dengan **Link catchment**. Poligon cekung dipotong sederhana (bagian bisa tersambung tipis); periksa hasilnya di peta. Catchment yang sudah dibagi per persen debit (Split flow) harus dikembalikan ke satu titik dulu.
- **Hujan di atas reservoir.** SWMM TIDAK otomatis menghitung hujan yang jatuh di node storage. Di model ini hujan itu dihitung lewat subcatchment `S_<reservoir>` (luas = luas permukaan, 100% impervious, tanpa infiltrasi, outlet = reservoir). Tombol **Reservoir rain** (Shift+R) menambahkannya bila belum ada. Tanpa subcatchment itu hujan di permukaan reservoir diabaikan.
- **Air masuk reservoir** dari: (1) saluran (inlet CIN_*), (2) limpasan catchment yang membuang langsung ke reservoir, (3) hujan di permukaannya (`S_<reservoir>`). Laporan reservoir menampilkan rincian dari laporan SWMM (Node Inflow Summary + Subcatchment Runoff Summary): total, dari saluran, dan langsung (per subcatchment). Kurva Qin pada grafik dihitung dari neraca massa per 5 menit sehingga bisa sedikit berbeda (puncaknya lebih tinggi beberapa persen) dari angka laporan SWMM; angka laporan SWMM lebih akurat. Keluaran = debit saluran/orifice yang berawal di reservoir. Evaporasi dan infiltrasi dasar reservoir tidak dihitung.


## Klik catchment & debit saluran
- **Klik catchment** (di dalam poligon atau titik hijau, alat Select): palet Properties menampilkan luas (ha dan m²), luas poligon, % impervious, lebar aliran, slope, tujuan air (node + persen), dan setelah Run: hujan, tinggi limpasan, koefisien limpasan, **debit puncak (m³/s)**, volume limpasan, serta debit puncak saluran yang tersambung di titik masuknya. Status bar juga menampilkan ringkasannya. Debit dibaca dari laporan SWMM (Subcatchment Runoff Summary); catchment yang dibagi per persen debit dijumlahkan.
- **Debit di saluran:** setelah Run, tiap saluran diberi label debit puncak (m³/s) di peta (View → Objects → *Peak flow labels*, bisa dimatikan). Klik saluran: status bar dan Properties menampilkan debit puncak, Q/Qfull, dan kecepatan maksimum.

## Precast, desain invert, dan penomoran junction

- **Design inverts** (tab Drainage): invert semua junction didesain ulang dari outfall ke hulu. Outfall dikunci (default +3,1 m), kemiringan saluran 0,2-0,3% mengikuti tanah sejauh rentangnya cukup, tangga mengikuti beda tinggi tanah. Dasar saluran selalu sama dengan invert junction (offset 0). Elevasi tanah tiap node diisi di Properties node (*Ground / road EL*); kalau kosong dipakai rim node.
- **Precast fit** (tab Analyze): katalog U80 (80x100), U100 (100x150), U150 (150x150), U200 (200x200), U250 (250x200), U300 (300x200) cm. Tinggi kebutuhan = top (tanah/jalan + 15 cm) - dasar saluran. **ADD** = kekurangan tinggi di atas unit (dinding cor di atas precast). **CUT** = unit lebih tinggi dari kebutuhan sehingga dipotong (sisa minimal 1,0 m). **Proud** = dasar sudah di atas/sama dengan tanah sehingga dinding menonjol.
- **Precast auto-size** (tab Drainage): pilih jumlah unit paling sedikit (paralel sampai 4) dari debit hasil run terakhir, Q/Qfull <= 0.99.
- **Renumber junctions** (tab Drainage): J1, J2, ... urut dari outfall ke hulu; RI_n / RO_n untuk masuk/keluar reservoir.

## Inlet reservoir tanpa saluran sampai ke dalam
Saluran cukup berhenti di tepi reservoir. Beri node itu peran *Outlet to reservoir* (RES_IN, nama `RI_*`); aplikasi membuat penghubung `CIN_<node>` 1 m ke reservoir terdekat secara otomatis (juga sebelum simulasi). Penghubung ini tidak digambar dan tidak masuk Problems, tabel precast, maupun quantity. Outlet reservoir tidak otomatis karena itu pengontrol debit keluar.

## Batas lebar saluran di tepi jalan
Dialog Precast: *Max channel width* (mis. 3 m), *Max channels per road* (2 = kiri dan kanan jalan), *Max wall height*. Kapasitas tambahan diambil dari tinggi dinding (kolom ADD), bukan lebar; dinding tidak dinaikkan melebihi tanah + lebihan top kecuali saluran memang menonjol. Kalau 1-2 saluran per jalan masih kurang, debit harus dialihkan lewat jalur tambahan (outfall baru).

## Layar utama lebih luas
- **F11** = mode fokus (panel samping, ribbon, dan toolbar disembunyikan; tekan lagi untuk kembali). Tab View: *Focus canvas*, *Collapse ribbon*, *Edit toolbar*.
- Klik 2x tab ribbon untuk melipat / mengunci ribbon. Di layar yang tingginya < 900 px ribbon mulai dalam mode auto-hide: klik tab untuk membuka, menutup sendiri saat mouse keluar.
- Di layar laptop (< 1700 px) Project Browser dan Properties digabung jadi tab dalam satu kolom.

## Elevasi node, editor profil, dan take-off volume

- **Pilih node**: grup *Channels at this node* menampilkan elevasi dasar dan top tiap saluran yang menempel. Ketik top langsung, atau pakai *Match tops* (tertinggi / terendah / sama dengan saluran tertentu), *Match bed to the node above*, dan *Set that node's bed by slope*.
- **Pilih saluran > Properties > Edit profile**: tarik titik kuning di gambar potongan untuk lebar dan tinggi, atau isi panjang, tebal dinding (tirus atas-dasar), pelat dasar, haunch, dinding peninggian cor, pasir urug, tulangan, panjang unit dan jenis sambungan. Pilih **Precast** atau **Cor konvensional**. Tinggi tambahan (ADD) di atas unit precast dihitung sebagai cor di tempat.
- **BIM > Concrete take-off**: CSV beton (precast / cor di tempat), sambungan (jumlah, panjang sealant, grout), bekisting, tulangan, pasir urug, dan bak kontrol.
- Tebal, tulangan, panjang unit dan celah sambungan adalah asumsi awal untuk takeoff, bukan desain struktur. Ganti dengan data pabrikan precast atau hitungan struktur.
- Export STEP / IFC memakai tebal dinding dari profil ini.

## Desain jalan, impor PDF / CAD, dan DXF cepat (Rust)

- **Insert > Road design**: edit potongan melintang jalan (ROW) per strip (median, aspal, kanstin, paving, taman, strip saluran, dst). Saluran digambar di strip-nya; merah berarti tidak muat. *Apply to road* mengisi lebar aspal, kemiringan melintang, bahu, dan jarak saluran dari as jalan.
- **Bangun sendiri**: edit tabel, atau *New road...* dari daftar titik XY atau dari layer as jalan di DXF.
- **From CAD (DXF) / From PDF**: membaca baris angka dimensi horizontal di gambar potongan. Teks PDF harus teks asli (bukan hasil plot yang diubah jadi garis). Jenis strip hanya tebakan dari template, cek lagi.
- **Editor profil saluran > Read dimensions from PDF / DXF**: menebak lebar, tinggi, tebal dinding (atas dan dasar), pelat dasar, dan pasir urug dari angka dimensi gambar detail precast. Hasilnya tebakan, cocokkan dengan gambar.
- **Ekstensi Rust (opsional)** di folder `rust/`: untuk DXF raksasa. Masterplan 134 MB: scan layer 0,2 detik (sebelumnya ±18 detik), impor CAD 11 detik (sebelumnya 85 detik), hasil sama persis. Tanpa ekstensi, aplikasi memakai ezdxf seperti biasa.


## Skenario, kalibrasi, terrain DEM, package, animasi hujan dan aliran
- **Analyze > Studies > Scenario manager**: simpan model aktif sebagai skenario, jalankan semua, bandingkan debit puncak outfall, volume banjir, jumlah saluran OVER/NEAR, Q/Qfull maks, panjang, beton, sambungan. Selisih terhadap skenario pertama (hijau = lebih baik). Bisa restore dan ekspor CSV. Disimpan di `<model>.scenarios/`.
- **Analyze > Studies > Calibration**: muat CSV observasi (waktu dalam jam atau tanggal-jam, nilai), pilih debit saluran atau kedalaman node, skala parameter dengan pengali (lebar/imperviousness/slope subcatchment, n Manning, depression storage, infiltrasi, n saluran, hujan), Run, lihat NSE, RMSE, PBIAS, R2, KGE, error puncak dan geser waktu puncak. "Apply to model" menulis pengali ke model (bisa di-undo). Hujan diskalakan lewat nilai TIMESERIES (SCF di SWMM hanya untuk salju). Belum ada optimasi otomatis.
- **Insert > Terrain > Ground from DEM**: GeoTIFF, ASCII grid, XYZ atau titik DXF; mengisi elevasi tanah node dan terrain 3D (warna elevasi + hillshade). Path DEM tersimpan di .road.json. Delineasi DAS dari DEM belum ada.
- **Manage > Package project / Open package**: zip model, data jalan, backdrop (dan hasil bila dipilih).
- **Tampilan 3D**: centang Terrain, Rain, Flow particles. Intensitas hujan mengikuti deret hujan model saat animasi, butiran air bergerak di saluran sesuai kecepatan dan arah aliran hasil simulasi.
