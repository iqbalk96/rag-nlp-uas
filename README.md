# Tanya Pasal

**Tanya Pasal** adalah aplikasi tanya-jawab peraturan perundang-undangan RI berbasis
*Retrieval-Augmented Generation* (RAG). Dokumennya berupa PDF dari
[peraturan.go.id](https://peraturan.go.id), dan setiap jawaban disertai sitasi sumber (file dan halaman).

## Arsitektur

```
PDF/TXT/DOCX ──► chunking ──► embedding ──► ChromaDB (vector DB)
 (data/)         (800 kar.,    (multilingual-   (index/chroma)
                  overlap 150)  e5-small)             │
                                                      ▼
Pertanyaan ──► embedding ──► top-k (cosine) ──► prompt + konteks ──► SEA-LION (Ollama) ──► jawaban [n]
```

| Komponen | Pilihan |
|---|---|
| Ekstraksi teks | `pypdf` (PDF), `python-docx` (DOCX) |
| Chunking | Per kalimat, 800 karakter, overlap 150 |
| Embedding | `intfloat/multilingual-e5-small` (384 dimensi, mendukung Bahasa Indonesia) |
| Vector DB | ChromaDB, persisten, indeks HNSW, jarak cosine |
| LLM | `aisingapore/Gemma-SEA-LION-v4.5-E2B-IT` via Ollama |
| Antarmuka | Streamlit |

**Kenapa ChromaDB?** Persisten (tidak dihitung ulang tiap start); menyimpan vektor, teks, dan metadata
(sumber, halaman) bersama sehingga sitasi mudah; mendukung filter metadata; HNSW tetap cepat saat korpus
membesar; embedded tanpa server sehingga mudah dipasang di Windows.

## Prasyarat

- Python 3.10+ (diuji pada 3.12)
- [Ollama](https://ollama.com) terpasang dan berjalan
- Sekitar 5 GB ruang disk (model LLM 4,4 GB + model embedding)
- RAM 8 GB atau lebih disarankan

## Cara menjalankan

Semua perintah dijalankan dari folder proyek.

### 1. Pasang dependensi

```bash
pip install -r requirements.txt
```

Jika koneksi lambat dan terjadi *read timeout*:

```bash
pip install --default-timeout=300 --retries 10 -r requirements.txt
```

### 2. Unduh model LLM

```bash
ollama pull aisingapore/Gemma-SEA-LION-v4.5-E2B-IT
```

Pastikan Ollama berjalan (`ollama list` harus berhasil).

### 3. Siapkan dokumen

Letakkan file PDF/TXT/MD/DOCX di folder `data/`. Folder ini sudah berisi PDF peraturan contoh.

> PDF harus memiliki lapisan teks. PDF hasil scan murni tanpa OCR akan menghasilkan chunk kosong.

### 4. Bangun indeks

```bash
python rag.py index
```

Proses ini meng-embed semua chunk dan menyimpannya di `index/chroma`. Ini **hanya perlu dilakukan sekali**
(atau saat dokumen berubah). Pada CPU, 4.206 chunk memakan sekitar 16 menit. Saat pertama kali dijalankan,
model embedding (~470 MB) diunduh otomatis.

### 5. Jalankan antarmuka web

```bash
streamlit run app.py
```

Buka http://localhost:8501. Pertanyaan pertama lebih lambat karena model dimuat ke memori.

UI terdiri dari tiga halaman (navigasi di sidebar):

| Halaman | Isi |
|---|---|
| Tanya jawab | Chat dengan proses berpikir model yang tampil langsung, jawaban streaming, dan sumber tiap jawaban |
| Pengaturan | Top-k, ambang skor, filter dokumen, temperature, tampil/matikan proses berpikir, unggah dokumen, ukuran chunk, dan bangun ulang indeks |
| Evaluasi | Hasil `evaluate.py` (hit-rate, MRR, akurasi jawaban) |

Pengaturan tersimpan otomatis per sesi browser dan langsung dipakai di halaman Tanya jawab.

Tampilan mengikuti gaya aplikasi chat modern: tema gelap, sidebar berisi merek, navigasi, dan riwayat, serta sapaan
dengan kolom input di tengah pada percakapan baru. Warna dan gaya diatur di `.streamlit/config.toml` dan `style.css`.

**Riwayat percakapan** ada di sidebar, seperti chatbot pada umumnya: tombol *Percakapan baru*, lalu daftar
percakapan lama (judulnya dari pertanyaan pertama). Klik salah satu untuk membukanya kembali; tombol
*Hapus percakapan ini* ada di halaman Tanya jawab. Riwayat (termasuk sumber dan proses berpikir) disimpan di
`chat_history.json`, jadi tetap ada setelah halaman dimuat ulang atau aplikasi dijalankan ulang.

### Alternatif: lewat terminal (tanpa UI)

```bash
python rag.py "Berapa lama paling lama Sidang KKEP harus menjatuhkan putusan?"
```

## Evaluasi

Set evaluasi ada di `eval_qa.json` (26 pertanyaan dari 14 PDF, ditambah 5 pertanyaan di luar dokumen).

```bash
python evaluate.py                                  # retrieval saja (~15 detik)
python evaluate.py --generate --out hasil.json      # + kualitas jawaban LLM (lambat, ~1 jam di CPU)
```

Metrik:
- **Hit-rate@k**: proporsi pertanyaan yang chunk relevannya masuk top-k.
- **MRR@k**: rata-rata 1/peringkat chunk relevan pertama.
- **Answer accuracy**: jawaban LLM memuat kata kunci jawaban yang benar (pencocokan kata kunci, jadi
  parafrase yang benar bisa terhitung salah; anggap sebagai batas bawah).
- **Refusal accuracy**: model menolak menjawab pertanyaan yang tidak ada di dokumen.

Hasil saat ini (`eval_results_full.json`):

| k | Hit-rate | MRR |
|---|---|---|
| 1 | 53,8% | 0,538 |
| 2 | 69,2% | 0,615 |
| 4 (default) | 76,9% | 0,638 |
| 8 | 84,6% | 0,651 |

Akurasi jawaban 76,9%; akurasi penolakan 100% (5 dari 5).

Kegagalan retrieval terutama pada pertanyaan definisi (misalnya "Apa yang dimaksud dengan CPPOB?"):
chunk definisi kalah oleh chunk lain yang menyebut istilah yang sama berulang kali. Perbaikan yang mungkin:
hybrid search (BM25 + vektor), re-ranker, atau model embedding yang lebih besar.

## Struktur folder

```
data/                  dokumen sumber (PDF/TXT/DOCX)
index/chroma/          indeks vektor ChromaDB (dibuat oleh `rag.py index`)
rag.py                 pipeline RAG: load, chunk, embed, ChromaDB, retrieve, generate
app.py                 titik masuk UI (navigasi halaman)
ui_common.py           pengaturan bersama dan fungsi pembantu UI
chat_store.py          penyimpanan riwayat percakapan (chat_history.json)
views/                 halaman UI: chat.py, settings.py, evaluation.py
style.css              gaya tampilan (tema gelap, sidebar, kolom input)
.streamlit/config.toml tema warna Streamlit
evaluate.py            skrip evaluasi kuantitatif
eval_qa.json           set pertanyaan evaluasi
eval_results*.json     hasil evaluasi
requirements.txt       dependensi
```

## Konfigurasi

Diubah di bagian atas `rag.py`:

| Variabel | Fungsi | Default |
|---|---|---|
| `LLM_MODEL` | Nama model di Ollama | `aisingapore/Gemma-SEA-LION-v4.5-E2B-IT` |
| `EMBED_MODEL` | Model embedding | `intfloat/multilingual-e5-small` |
| `OLLAMA_URL` | Alamat server Ollama | `http://localhost:11434` |

Ukuran chunk, overlap, dan top-k dapat diubah dari halaman Pengaturan di UI. Perubahan ukuran chunk dan overlap
memerlukan pembangunan ulang indeks.

## Pemecahan masalah

| Gejala | Penyebab / solusi |
|---|---|
| `Connection refused` ke port 11434 | Ollama belum berjalan. Buka aplikasi Ollama atau jalankan `ollama serve`. |
| `model not found` | Jalankan `ollama pull aisingapore/Gemma-SEA-LION-v4.5-E2B-IT`. |
| "Indeks belum ada" di UI | Jalankan `python rag.py index` terlebih dahulu. |
| `Tidak ada dokumen di data/` | Folder `data/` kosong atau formatnya tidak didukung. |
| Jawaban sangat lambat | Normal di CPU. Pertanyaan pertama memuat model; berikutnya lebih cepat. |
| `UnicodeEncodeError` saat mencetak di Windows | Jalankan dengan `PYTHONIOENCODING=utf-8`. |
