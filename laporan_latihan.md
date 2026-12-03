# Laporan Latihan: Tree-sitter, Analisis Semantik, dan DSL EBNF dengan Lark

**Target Source Code:** `tugas1-3/simple_order_management.py`  
**Proyek Pipeline DSL:** `dsl-code-analyzer/`

---

## 1. Menghasilkan Parse Tree dengan Tree-sitter

Source code `tugas1-3/simple_order_management.py` di-parse menggunakan `tree-sitter-python` melalui skrip `tugas1-3/jelajah.py` dan menghasilkan **535 baris** struktur pohon sintaks yang tersimpan di `tugas1-3/simple_order_management_tree.txt`.

Cuplikan struktur parse tree pada kelas `Product`:
```text
module [2:0]
  class_definition [2:0]
    name: identifier [2:6]
    body: block [3:4]
      function_definition [3:4]
        name: identifier [3:8]
        parameters: parameters [3:16]
          identifier [3:17]
          typed_parameter [3:23]
            identifier [3:23]
            type: type [3:35]
              identifier [3:35]
...
```

---

## 2. Pengamatan Parse Tree, Perbandingan Tertulis, dan Derivasi Parameter Objek

### a. Perbandingan Parse Tree Tree-sitter vs Pengerjaan Tertulis
- **Kesesuaian Struktur:** Hierarki utama (`module` -> `class_definition` -> `function_definition` -> `parameters` / `block`) konsisten dengan pohon yang digambar secara tertulis.
- **Perbedaan Detail Grammar `tree-sitter-python`:**
  1. Literal string tidak berhenti sebagai satu node daun `(string)`, melainkan dipecah menjadi node `string` dengan 3 child: `string_start`, `string_content`, dan `string_end`.
  2. Token anonim (`class`, `def`, `:`, `(`, `)`, `,`, `.`) tidak ditampilkan pada output `jelajah.py` karena hanya menelusuri node bernama (`is_named`).
  3. Operasi `self.total += ...` (baris 26) direpresentasikan sebagai node `augmented_assignment`.

### b. Derivasi Parsing Parameter dari Objek
1. **Pada definisi method (`def add_item(self, product: Product, quantity: int):` baris 17):**
   - `self` diparsing sebagai `identifier` tanpa anotasi tipe.
   - `product: Product` diturunkan menjadi `typed_parameter` yang berisi `identifier` (`product`) dan field `type: type` (`Product`).
   ```text
   parameters [17:16]
     identifier [17:17]            # self
     typed_parameter [17:23]       # product: Product
       identifier [17:23]
       type: type [17:32]
         identifier [17:32]
   ```
2. **Pada pemanggilan method objek (`order.add_item(product1, 1)` baris 103):**
   - Pemanggilan method diturunkan sebagai node `call`, dengan field `function: attribute` (`object: identifier` -> `order`, `attribute: identifier` -> `add_item`) serta `arguments: argument_list` berisi `identifier` (`product1`) dan `integer` (`1`).
3. **Pada akses atribut objek bersarang (`self.items.append(...)` baris 21):**
   - Diturunkan sebagai node `attribute` bersarang di dalam field `object`.

---

## 3. Analisis Semantik (Tipe & Scope) dari Parse Tree

Tree-sitter hanya membangun struktur sintaks (`has_error = False` pada `simple_order_management.py`), sehingga tidak otomatis mendeteksi kesalahan tipe atau atribut. Analisis semantik dibangun di atas parse tree Tree-sitter menggunakan `tugas1-3/analisis_semantik.py`.

Hasil eksekusi (`tugas1-3/analisis_semantik_output.txt`):
```text
=== TABEL SIMBOL (KELAS & FUNGSI) ===
Class Product: attrs=['name', 'price', 'product_id'], methods=['__init__']
Class Order: attrs=['customer', 'items', 'status', 'total'], methods=['__init__', 'add_item', 'apply_discount', 'calculate_tax']
Class OrderService: attrs=['orders'], methods=['__init__', 'create_order', 'process_order', 'find_order', 'generate_report']
Functions: ['calculate_bulk_price', 'main']

=== HASIL ANALISIS SEMANTIK (TIPE & SCOPE) ===
[ATTRIBUTE ERROR] Baris 61: kelas 'Order' tidak memiliki atribut atau method 'id' (`order.id`)
[TYPE WARNING] Baris 83: tipe generik 'list' pada parameter 'products' tidak spesifik (sebaiknya list[T])
[TYPE ERROR] Baris 92: tidak bisa menjumlahkan 'str' dengan 'float' -> `"Total: " + total`
```

---

## 4. Grammar DSL EBNF dengan Interpreter Lark & Perbandingan

### a. Arsitektur Pipeline (`dsl-code-analyzer/`)
Mengikuti tahapan pada slide perkuliahan, sistem static code analyzer dibangun dengan memisahkan *source code* dan *aturan DSL*:
1. **Jalur A — Source Code (`treesitter/parser.py`, `treesitter/extractor.py`):** Mem-parse kode Python menjadi CST, lalu mengekstrak `program_info` (daftar fungsi, `parameter_count`, `operators`, `has_return`, `return_variables`, serta `numeric_literal_types`: `int` / `float`).
2. **Jalur B — DSL EBNF & Lark (`dsl/grammar.lark`, `dsl/parser.py`):** Mendefinisikan grammar EBNF untuk aturan deklaratif (`CHECK FUNCTION ... END` dan `rule ... has_type int|float`) dan mem-parse-nya dengan `Lark(parser="lalr")`.
3. **Interpreter & Rule Evaluator (`dsl/interpreter.py`):** `_RuleTransformer` mengubah parse tree DSL menjadi objek `Rule`, lalu `evaluate_all` membandingkannya dengan `program_info`.
4. **Report Generator & CLI (`reports/result.py`, `main.py`):** Menampilkan status `PASS` / `FAIL` dan ringkasan hasil.

### b. Hasil Pengujian Tipe Numerik (`int`/`float`) pada `simple_order_management.py`
Dengan aturan `numeric_literal_types has_type int` dan `numeric_literal_types has_type float`:
- Terdeteksi 14 literal `int` dan 2 literal `float` (`0.0`, `0.11`).
- Laporan: `PASS has_int_literal`, `PASS has_float_literal`, `PASS has_function`, `PASS has_main_guard` (`4 passed, 0 failed`).

### c. Hasil Pengujian Mini Project (`CHECK FUNCTION calculate_area`) — 4 Variasi
Aturan target pada `rules/assignment.dsl`:
```text
CHECK FUNCTION calculate_area
    PARAMETERS COUNT 2
    REQUIRE OPERATOR *
    REQUIRE RETURN
    REQUIRE RETURN VARIABLE result
END
```

| Variasi Uji | Berkas | Hasil Evaluasi | Ringkasan |
| :--- | :--- | :--- | :--- |
| 1. Program benar | `source/uji_1_benar.py` | Semua aturan `PASS` | `5 passed, 0 failed, 5 total` |
| 2. Operator salah (`+`) | `source/uji_2_operator_salah.py` | `FAIL calculate_area.operator_*` (`operators=['+']`) | `4 passed, 1 failed, 5 total` |
| 3. Return hilang | `source/uji_3_return_hilang.py` | `FAIL calculate_area.has_return` & `return_variable_result` | `3 passed, 2 failed, 5 total` |
| 4. Parameter salah (`1`) | `source/uji_4_parameter_salah.py` | `FAIL calculate_area.parameter_count` (`parameter_count=1`) | `4 passed, 1 failed, 5 total` |

### d. Perbandingan Hasil No. 3 vs No. 4

| Aspek | No. 3 (Analyzer Semantik Tree-sitter) | No. 4 (`dsl-code-analyzer`: Lark EBNF + Tree-sitter) |
| :--- | :--- | :--- |
| **Fokus Analisis** | Semantik mendalam: *symbol table* kelas/fungsi, *scope* variabel, resolusi atribut (`order.id`), dan kompatibilitas tipe ekspresi (`str + float`). | Pemeriksaan aturan deklaratif berbasis struktur fungsi, metrik, dan keberadaan tipe literal numerik (`int` / `float`). |
| **Fleksibilitas Aturan** | Aturan pemeriksaan tertulis langsung (*hardcoded*) di dalam kode Python. | Aturan disimpan terpisah di file `.dsl` sehingga mudah diubah/ditambah tanpa mengubah kode Python interpreter. |
| **Temuan pada `simple_order_management.py`** | Menemukan 3 kesalahan semantik spesifik per baris (baris 61, 83, dan 92). | Memvalidasi keberadaan tipe literal `int`/`float` (`PASS`) serta memverifikasi struktur fungsi target (`PASS`/`FAIL`). |
| **Kesimpulan** | Keduanya saling melengkapi: Tree-sitter menyediakan CST akurat untuk ekstraksi struktur, sementara DSL + Lark memudahkan penulisan aturan pemeriksaan yang deklaratif dan *reusable*. |
