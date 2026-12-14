# Panduan menyiapkan file CAD input (layout saluran)

Tujuan: hasil gambar dan model SWMM tidak acak-acakan. Program membaca **garis**, jadi garis harus rapi secara topologi.

## 1. Aturan layer
| Layer | Isi | Aturan |
|---|---|---|
| `SALURAN U 80` (atau nama lain, atur di program) | **muka luar saluran sisi jalan**, 1 garis per saluran per sisi jalan | polyline LINE/LWPOLYLINE, bukan SPLINE/ARC bulge; elevasi Z = 0 |
| `SALURAN SEBERANG` (disarankan baru) | garis penyeberangan jalan (gorong-gorong) tegak lurus jalan | terpisah dari garis sejajar jalan |
| `OUTFALL` | titik/lingkaran kecil di ujung buang | 1 per outfall |
| `RESERVOIR` | poligon tertutup kolam/reservoir | closed polyline |
| `AS JALAN` / `ROW 60,50,32,23` | as jalan + kelas ROW | satu as per ruas, tidak putus di persimpangan |
| `IL SALURAN` | teks IL (opsional) | teks tepat di dekat ujung saluran |

## 2. Aturan topologi (penyebab utama hasil ngaco)
1. **Setiap ujung garis harus menyentuh garis lain (jarak 0)** - pakai `OSNAP Endpoint/Nearest` atau `EXTEND`/`FILLET R=0`. Celah 0.4 m sampai 30 m tadi bikin saluran dianggap putus.
2. **Perpotongan = ada titik.** Dua garis yang berpotongan harus di-`BREAK` di titik potong dan di situ ada bak. Silang tanpa titik membuat program tidak tahu mereka bertemu atau saling melintas.
3. **Pertemuan saluran: semua garis bertemu di SATU titik** (bukan 3 garis berdekatan beberapa meter). Bak ganda < 3 m digabung.
4. **Tidak ada garis dobel / menumpuk** (`OVERKILL`). Satu saluran satu garis.
5. **Jangan ada ujung menggantung** kecuali ujung hulu saluran yang memang ditandai node atau outfall.
6. **Garis sejajar jalan harus ada di sisi jalan yang benar**; program menaruh badan saluran menjauhi as jalan.
7. **Penyeberangan jalan digambar sebagai garis lurus** dari bak ke bak (di layer seberang), bukan zigzag.
8. **Lebar saluran jangan dipaksa dari gambar.** Ukuran datang dari SWMM; cek strip saluran ROW (1/2/4 m) cukup atau tidak (`cek_lebar_saluran_vs_ROW.csv`).
9. Satu **sistem koordinat** untuk semua file (masterplan, INF, model). Jangan ada salinan gambar di koordinat lain (mis. kluster Y+30000 / Y-20000).
10. Satuan meter, skala 1:1.

## 3. Aturan model SWMM yang mengikuti
- Node SWMM harus **tepat di garis layout** (toleransi 0.5 m). Program memeriksa ini (`NODE_JAUH`).
- Hindari node dempet < 3 m (`NODE_DEMPET`).
- Dead-end (ujung buntu) wajib diputuskan: sambung ke saluran mana atau jadikan outfall.
- Elevasi tanah: sediakan titik elevasi merata (jarak <= 100 m) di masterplan.

## 4. Urutan kerja yang disarankan
1. Rapikan garis di CAD (`OVERKILL`, `PEDIT Join`, `BREAK` di perpotongan, `EXTEND` ujung).
2. Jalankan **Cek input CAD** di program / tool MCP `check_cad_layout` -> `cek_input_cad.csv` + `cek_input_cad_penanda.dxf`. Buka penanda sebagai xref, perbaiki yang merah (tinggi) dulu.
3. Ulangi sampai tidak ada masalah tingkat tinggi.
4. Baru `export_plan_inf` untuk gambar.
