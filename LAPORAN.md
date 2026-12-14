# Laporan Proyek UAS: Tanya Pasal

**Sistem Tanya-Jawab Peraturan Perundang-undangan RI berbasis Retrieval-Augmented Generation (RAG)**

Mata kuliah: Natural Language Processing (UAS)

---

## 1. Latar Belakang

Peraturan perundang-undangan berjumlah besar, panjang, dan berbahasa formal, sehingga mencari satu
ketentuan (misalnya batas waktu, besaran sanksi, atau definisi istilah) memakan waktu. Model bahasa besar
(LLM) dapat menjawab pertanyaan dengan lancar, tetapi bila dipakai sendiri ia dapat mengarang pasal atau
angka yang tidak ada. Untuk dokumen hukum, jawaban yang keliru lebih berbahaya daripada tidak menjawab.

*Retrieval-Augmented Generation* (RAG) mengatasi hal ini dengan mengambil bagian dokumen yang relevan lebih
dahulu, lalu meminta LLM menjawab hanya dari bagian tersebut dan menyebut sumbernya.

## 2. Tujuan

1. Membangun sistem tanya-jawab atas 16 dokumen peraturan (PDF) yang menjawab dalam Bahasa Indonesia.
2. Setiap jawaban disertai sitasi sumber (nama file dan halaman).
3. Sistem menolak menjawab bila informasi tidak ada di dokumen.
4. Mengukur kualitas retrieval dan generasi secara kuantitatif.

## 3. Data

Sumber: PDF dari [peraturan.go.id](https://peraturan.go.id), disimpan di `data/`. Jumlah dokumen: **16**.

| Jenis | Dokumen |
|---|---|
| Undang-Undang | UU No. 1 Tahun 2024 |
| Peraturan Pemerintah | PP No. 30 Tahun 2026, PP No. 44 Tahun 2025 |
| Peraturan Presiden | Perpres No. 37, 38, 40 Tahun 2026 |
| Peraturan Menteri Keuangan | Permenkeu No. 81, 83, 84 Tahun 2026 |
| Peraturan Menteri Hukum | Permenkum No. 27, 28 Tahun 2026 |
| Peraturan OJK | POJK No. 22, 23 Tahun 2026 |
| Peraturan lembaga | Polri No. 4/2026, BPOM No. 26/2026, BPJPH No. 11/2026 |

Seluruh dokumen menghasilkan **4.206 chunk** setelah diproses. PDF harus memiliki lapisan teks; PDF hasil
pindai tanpa OCR menghasilkan chunk kosong.

## 4. Metode dan Arsitektur

```
PDF/TXT/DOCX ──► chunking ──► embedding ──► ChromaDB
 (data/)         (800 kar.,    (multilingual-   (index/chroma)
                  overlap 150)  e5-small)             │
                                                      ▼
Pertanyaan ──► embedding ──► top-k (cosine) ──► prompt + konteks ──► LLM (Ollama) ──► jawaban [n]
```

| Tahap | Implementasi | Fungsi di `rag.py` |
|---|---|---|
| Ekstraksi teks | `pypdf` (PDF), `python-docx` (DOCX), baca langsung (TXT/MD) | `load_documents` |
| Chunking | Per kalimat, maksimum 800 karakter, overlap 150 karakter, chunk di bawah 40 karakter dibuang | `chunk_text`, `build_chunks` |
| Embedding | `intfloat/multilingual-e5-small` (384 dimensi, multibahasa), vektor dinormalisasi, prefiks `passage: ` / `query: ` sesuai ketentuan e5 | `embed` |
| Vector DB | ChromaDB persisten, indeks HNSW, jarak cosine; metadata `source` dan `page` | `get_collection`, `build_index` |
| Retrieval | Top-k (default 4), opsional filter per dokumen, skor = 1 − jarak cosine | `retrieve` |
| Generasi | `aisingapore/Gemma-SEA-LION-v4.5-E2B-IT` lewat Ollama, streaming, temperature 0,2 | `generate_events` |
| Antarmuka | Streamlit (tiga halaman) | `app.py`, `views/` |

### 4.1 Pemilihan komponen

- **ChromaDB**: persisten sehingga indeks tidak dihitung ulang; menyimpan vektor, teks, dan metadata dalam
  satu tempat sehingga sitasi mudah; mendukung filter metadata; HNSW tetap cepat saat korpus membesar;
  berjalan embedded tanpa server sehingga mudah dipasang di Windows.
- **multilingual-e5-small**: mendukung Bahasa Indonesia dan cukup ringan untuk CPU (indeks 4.206 chunk
  selesai sekitar 16 menit).
- **SEA-LION (Gemma)**: model yang dilatih untuk bahasa Asia Tenggara, berukuran 4,4 GB sehingga dapat
  berjalan lokal.
- **Chunk per kalimat**: menjaga kalimat tidak terpotong di tengah, dengan overlap agar konteks antar
  chunk tidak hilang.

### 4.2 Kendali halusinasi

Prompt sistem (`SYSTEM_PROMPT`) mewajibkan model menjawab hanya dari konteks, menyebut sumber dengan format
`[n]`, dan menyatakan "informasi tidak ditemukan dalam dokumen" bila jawabannya tidak ada. Konteks yang
diberikan ke model diberi nomor beserta nama file dan halaman, sehingga `[n]` dapat ditelusuri.

## 5. Antarmuka Pengguna

Aplikasi Streamlit dijalankan dengan `streamlit run app.py`. Halaman:

| Halaman | Isi |
|---|---|
| Tanya jawab | Chat dengan jawaban streaming, proses berpikir model yang dapat ditampilkan, dan daftar sumber per jawaban |
| Pengaturan | Top-k, ambang skor, filter dokumen, temperature, unggah dokumen, ukuran chunk, bangun ulang indeks |
| Evaluasi | Menampilkan hasil `evaluate.py` |

Riwayat percakapan disimpan di `chat_history.json` (termasuk sumber dan proses berpikir) dan ditampilkan di
sidebar. Tema gelap/terang diatur di `.streamlit/config.toml` dan `style.css`.

## 6. Evaluasi

### 6.1 Set uji

`eval_qa.json` berisi **26 pertanyaan** yang bersumber dari 14 PDF, masing-masing dengan `source`, frasa
bukti (`evidence`), dan kata kunci jawaban (`answer_keywords`), ditambah **5 pertanyaan di luar dokumen**
(misalnya "Siapa pemenang Piala Dunia 2022?") untuk menguji penolakan.

### 6.2 Metrik

- **Hit-rate@k**: proporsi pertanyaan yang chunk relevannya masuk top-k. Chunk dianggap relevan bila berasal
  dari file yang benar dan memuat frasa bukti.
- **MRR@k**: rata-rata 1/peringkat chunk relevan pertama.
- **Answer accuracy**: jawaban LLM memuat semua kata kunci jawaban (pencocokan teks).
- **Refusal accuracy**: model menolak pertanyaan di luar dokumen.

### 6.3 Hasil retrieval

Sumber: `eval_results_full.json` (waktu hitung 16,8 detik).

| k | Hit-rate | MRR |
|---|---|---|
| 1 | 53,8% | 0,538 |
| 2 | 69,2% | 0,615 |
| 4 (default) | 76,9% | 0,638 |
| 8 | 84,6% | 0,651 |

Pada k = 8, empat pertanyaan tidak mendapat chunk relevan: q03, q09, q10, q11. Dua pertanyaan lain baru
ditemukan di peringkat 5 (q20) dan 7 (q16), sehingga tidak terjangkau oleh k = 4.

### 6.4 Hasil generasi

Dengan k = 4 (waktu hitung 3.341 detik, sekitar 56 menit di CPU):

| Metrik | Hasil |
|---|---|
| Answer accuracy (skor otomatis) | 76,9% (20 dari 26) |
| Refusal accuracy | 100% (5 dari 5) |

**Koreksi atas skor otomatis.** Pemeriksaan manual jawaban di `eval_results_full.json` menunjukkan dua
jawaban yang dihitung benar sebenarnya penolakan:

- q20 ("Surat Tagihan PNBP"): model menjawab "tidak ditemukan", tetapi kata kunci `tagihan` ikut muncul
  dalam kalimat penolakan.
- q22 (tarif pelatihan): model menjawab "Informasi tidak ditemukan dalam dokumen", tetapi kata kunci `tidak`
  cocok dengan kata "tidak" pada penolakan.

Bila keduanya dikoreksi, akurasi jawaban yang sebenarnya adalah **18 dari 26 (69,2%)**. Skor 76,9% pada
README sebaiknya dibaca sebagai batas atas. Sebaliknya, pencocokan kata kunci dapat menghitung salah
parafrase yang benar, jadi angka ini bukan nilai yang pasti.

### 6.5 Analisis kegagalan

| Pertanyaan | Retrieval | Jawaban | Penyebab |
|---|---|---|---|
| q03 (surat panggilan, Polri) | Gagal top-8 | Ditolak | Frasa "3 hari kalender sebelum" tidak terambil |
| q09, q10 (definisi CPPOB, BPOM) | Gagal top-8 | Ditolak | Chunk definisi kalah oleh chunk lain yang menyebut istilah sama berulang |
| q11 (definisi "Hari", BPOM) | Gagal top-8 | Salah | Idem; model menyebut batas waktu lain |
| q12 (anggota majelis, BPJPH) | Peringkat 2 | Salah | Retrieval benar; jawaban "3 orang" tidak memuat kata kunci "ganjil" |
| q16 (pidana kesusilaan, UU 1/2024) | Peringkat 7 | Ditolak | Chunk relevan di luar top-4 |
| q20 (Surat Tagihan PNBP) | Peringkat 5 | Ditolak | Chunk relevan di luar top-4 (lihat 6.4) |

Pola utama: **pertanyaan definisi** paling sulit karena embedding menilai kemiripan topik, bukan kehadiran
kalimat definisi. Model sendiri berperilaku konservatif: pada seluruh kegagalan retrieval ia menolak
menjawab (kecuali q11), bukan mengarang, dan menolak 100% pertanyaan di luar dokumen.

## 7. Kesimpulan

1. Pipeline RAG lengkap berjalan lokal: ekstraksi, chunking, embedding, ChromaDB, retrieval, generasi
   dengan sitasi, dan antarmuka web.
2. Retrieval menjangkau chunk relevan pada 76,9% pertanyaan di top-4 dan 84,6% di top-8.
3. Akurasi jawaban 69,2% (setelah koreksi manual) pada 26 pertanyaan; penolakan pertanyaan di luar dokumen
   100%. Perilaku menolak daripada mengarang sesuai tujuan untuk domain hukum.
4. Bottleneck utama ada di retrieval, bukan di LLM.

## 8. Keterbatasan

- Set uji kecil (26 + 5 pertanyaan), sehingga selisih satu pertanyaan mengubah skor sekitar 3,8 poin.
- Penilaian jawaban berbasis kata kunci, bukan penilaian semantik atau penilaian manusia.
- Pertanyaan di luar dokumen hanya 5 dan bersifat umum; belum diuji pertanyaan yang hampir relevan
  (misalnya pasal yang mirip tetapi tidak ada).
- PDF tanpa lapisan teks tidak terbaca; belum ada OCR.
- Tidak membedakan versi atau status berlaku peraturan.
- Evaluasi generasi lambat di CPU (sekitar 56 menit).
- Jawaban bukan nasihat hukum dan perlu diverifikasi terhadap naskah resmi.

## 9. Saran Pengembangan

1. **Hybrid search** (BM25 + vektor) untuk istilah dan frasa persis seperti "CPPOB" dan "paling lambat 3 hari".
2. **Re-ranker** (cross-encoder) pada top-20 sebelum dipilih top-4.
3. **Chunking berbasis struktur** (per pasal/ayat), sehingga satu pasal tidak terpecah dan definisi di Bab I
   menjadi chunk tersendiri.
4. Model embedding lebih besar (`multilingual-e5-base/large`).
5. Naikkan top-k default dari 4 ke 8 (hit-rate naik 7,7 poin), dengan mempertimbangkan konteks yang lebih
   panjang bagi LLM.
6. Penilaian jawaban dengan LLM-as-judge atau penilaian manual, dan perbesar set uji.

## 10. Cara Reproduksi

```bash
pip install -r requirements.txt
ollama pull aisingapore/Gemma-SEA-LION-v4.5-E2B-IT
python rag.py index                              # bangun indeks (~16 menit di CPU)
streamlit run app.py                             # UI di http://localhost:8501
python evaluate.py                               # evaluasi retrieval (~15 detik)
python evaluate.py --generate --out hasil.json   # + evaluasi generasi (~1 jam di CPU)
```

## 11. Struktur Proyek

```
data/                  dokumen sumber (16 PDF)
index/chroma/          indeks vektor ChromaDB
rag.py                 pipeline RAG
app.py, ui_common.py   antarmuka Streamlit
views/                 halaman chat, pengaturan, evaluasi
chat_store.py          penyimpanan riwayat percakapan
evaluate.py            skrip evaluasi
eval_qa.json           set pertanyaan evaluasi
eval_results*.json     hasil evaluasi
```
