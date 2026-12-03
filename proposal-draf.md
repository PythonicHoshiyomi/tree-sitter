# Proposal Proyek: Generator Dokumentasi Endpoint API Otomatis Berbasis Tree-sitter

### 1. Judul
**Ekstraktor dan Generator Daftar Endpoint API Otomatis dari Kode Route Express.js Menggunakan Tree-sitter**

---

### 2. Masalah
Pada aplikasi web *enterprise* berskala besar, sinkronisasi antara implementasi kode *routing* dan dokumentasi API (misalnya Swagger/OpenAPI atau wiki internal) sering kali tidak konsisten (*documentation drift*). Pengembang sering memperbarui path endpoint, mengubah HTTP method, atau menambahkan *middleware* otentikasi tanpa memperbarui dokumen API. Hal ini dialami oleh tim pengembang backend, frontend, dan QA yang kesulitan mengetahui daftar rute API yang benar-benar aktif di lingkungan produksi. Pendekatan regex sederhana sering gagal mengenali rute yang dipecah dalam router modular (`router.use(...)`), rute bertingkat, atau rute multi-baris.

---

### 3. Kenapa Tidak Cukup dengan AI Saja
Menganalisis puluhan ribu baris kode rute menggunakan AI coding agent (LLM) di setiap siklus CI/CD membutuhkan biaya token yang mahal, memiliki latensi tinggi (berkisar puluhan detik hingga menit), dan bersifat probabilistik (bisa melewatkan endpoint atau salah menginterpretasikan string). Sebaliknya, analisis berbasis Tree-sitter bersifat **deterministik 100%**, mengeksekusi ribuan file dalam hitungan milidetik, berbiaya token nol, dan dapat dijalankan secara andal sebagai *pre-commit hook* atau *quality gate* pada pipeline CI/CD.

---

### 4. Bahasa dan Framework Target
- **Bahasa & Framework:** JavaScript / TypeScript (Node.js & Express.js).
- **Grammar Tree-sitter:** `tree-sitter-javascript` dan `tree-sitter-typescript` (tersedia resmi di PyPI/npm).

---

### 5. Contoh Kode Target

#### a. Kode yang Harus Terdeteksi:
```javascript
// Definisi route standar & chained route
app.get('/api/v1/users', authMiddleware, userController.getAll);
router.post('/auth/login', validateLogin, authController.login);
app.route('/orders')
   .get(orderController.list)
   .delete(orderController.remove);
```

#### b. Kode yang Tidak Boleh Terdeteksi (False Positive):
```javascript
// Pemanggilan method HTTP client (misal: axios / fetch wrapper)
axios.get('/external/weather-data');
apiClient.post('/sync-inventory', payload);
// Pemanggilan method objek biasa
cache.get('user_session_123');
```

---

### 6. Rancangan Query (S-Expression)
Query untuk menangkap pemanggilan method rute pada objek `app` atau `router`:
```scheme
(call_expression
  function: (member_expression
    object: (identifier) @router_obj
    property: (property_identifier) @http_method
    (#match? @http_method "^(get|post|put|patch|delete)$"))
  arguments: (arguments
    .
    (string) @route_path)
  @route_definition)
```

---

### 7. Bentuk Output
1. **Laporan Terminal (CLI):** Tabel ringkas berisi HTTP Method, Route Path, dan lokasi berkas (`file:baris`).
2. **File Spesifikasi JSON / OpenAPI v3:** Format JSON standar yang dapat diimpor langsung ke Postman atau Swagger UI.

---

### 8. Cara Evaluasi
- **Repositori Uji:** Repositori open-source Express.js nyata di GitHub (misal: `goldbergyoni/nodebestpractices` atau proyek REST API backend enterprise).
- **Metode Evaluasi:** Uji presisi dan *recall* secara manual terhadap minimal 30 endpoint acak dari repositori target untuk membuktikan bahwa tidak ada endpoint yang terlewat dan tidak ada panggilan HTTP client yang salah terdeteksi.

---

### 9. Rencana Kerja dan Risiko

| Minggu | Target Capaian |
| :---: | :--- |
| **Minggu 1** | Studi AST Express.js & pembuatan query penangkap rute dasar (`app.get`, `app.post`). |
| **Minggu 2** | Penanganan rute bersarang (*nested router* / `app.use('/prefix', subRouter)`). |
| **Minggu 3** | Pembangunan CLI generator dan format output JSON / OpenAPI v3. |
| **Minggu 4** | Pengujian pada repositori open-source nyata dan penyusunan laporan akhir. |

- **Risiko & Mitigasi:** *Mount path* modular (`app.use('/prefix', subRouter)`) memerlukan pelacakan relasi antar-file. **Mitigasi:** Pada tahap awal, tool membatasi skop pada perakitan rute statis dalam satu berkas atau berbasis konvensi struktur direktori rute.
