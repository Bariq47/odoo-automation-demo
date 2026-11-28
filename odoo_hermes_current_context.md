# Odoo + Hermes — Project Context & Current Progress

## 1. Project Overview

Project ini adalah integrasi **Odoo 19 Community** dengan sistem **Hermes / AI automation**.

Tujuan utamanya adalah membuat Hermes dapat berinteraksi dengan Odoo melalui API custom, terutama untuk operasi:

- Partners / Customer / Vendor
- Products
- Stock / Inventory
- Stock Receipt
- Stock Delivery
- Internal Transfer
- Stock Scrap
- Stock Picking actions
- Stock Adjustments

Environment utama:

- Odoo: **19 Community**
- Odoo berjalan di Docker
- Project path di server:
  ```text
  ~/odoo-ai
  ```
- Custom addon:
  ```text
  odoo/addons/custom/ai_automation
  ```
- Controller utama yang sedang dikerjakan:
  ```text
  odoo/addons/custom/ai_automation/controllers/stock_operations.py
  ```
- API authentication menggunakan:
  ```text
  Authorization: Bearer ${ODOO_API_KEY}
  ```
- Base URL API menggunakan:
  ```text
  ${ODOO_URL}
  ```

---

## 2. Tujuan Pengerjaan Saat Ini

Fokus saat ini adalah memastikan **Stock Operations API** di `ai_automation` benar-benar dapat menjalankan operasi inventory Odoo.

Target akhirnya:

```text
Hermes
   ↓
Custom Odoo API
   ↓
stock_operations.py
   ↓
Odoo Stock Models
   ↓
Stock Picking / Stock Move / Scrap
   ↓
Inventory Odoo
```

Kita ingin memastikan API tidak hanya memberikan response HTTP yang benar, tetapi benar-benar membuat transaksi stock yang valid di Odoo.

---

# 3. File yang Sedang Menjadi Fokus

File:

```text
odoo/addons/custom/ai_automation/controllers/stock_operations.py
```

Function yang ditemukan:

```text
14:  _response()
17:  _error()
23:  _get_payload()
27:  _to_int()
36:  _to_quantity()
50:  _get_pagination()
65:  _get_picking_data()
116: _get_scrap_data()
149: _get_adjustment_data()

176: get_stock_pickings()
271: get_stock_picking()

299: _create_picking()

589: create_stock_receipt()
613: create_stock_delivery()
637: create_stock_transfer()

661: assign_stock_picking()
704: validate_stock_picking()
951: cancel_stock_picking()

999: get_stock_adjustments()

1094: create_stock_scrap()
1322: get_stock_scraps()
```

Helper function seperti `_response()`, `_error()`, `_get_payload()`, dll. tidak dipanggil langsung menggunakan curl karena bukan HTTP endpoint.

---

# 4. Endpoint Stock Operations

Endpoint yang tersedia:

| Operation | Method | Endpoint |
|---|---|---|
| List pickings | GET | `/api/hermes/stock-pickings` |
| Get picking | GET | `/api/hermes/stock-pickings/<id>` |
| Create receipt | POST | `/api/hermes/stock-receipts` |
| Create delivery | POST | `/api/hermes/stock-deliveries` |
| Create transfer | POST | `/api/hermes/stock-transfers` |
| Assign picking | POST | `/api/hermes/stock-pickings/<id>/assign` |
| Validate picking | POST | `/api/hermes/stock-pickings/<id>/validate` |
| Cancel picking | POST | `/api/hermes/stock-pickings/<id>/cancel` |
| Get adjustments | GET | `/api/hermes/stock-adjustments` |
| Create scrap | POST | `/api/hermes/stock-scraps` |
| Get scraps | GET | `/api/hermes/stock-scraps` |

---

# 5. Data Odoo yang Sudah Diverifikasi

## Picking Types

Hasil Odoo shell:

```text
1  Receipts          incoming  1  source=1   destination=5
7  Internal Transfers internal 1  source=5   destination=5
2  Delivery Orders   outgoing  1  source=5   destination=2
9  Receipts          incoming  1  source=1   destination=20
15 Internal Transfers internal 1  source=20  destination=20
10 Delivery Orders   outgoing  1  source=20  destination=2
```

Artinya terdapat picking type untuk:

- Incoming / Receipt
- Outgoing / Delivery
- Internal Transfer

dan terdapat konfigurasi untuk warehouse/location kedua.

---

# 6. Product yang Sudah Diverifikasi

Beberapa product:

```text
3  [PLC-OMR-CP1E] Omron CP1E PLC
2  [PLC-SIE-1212C] Siemens SIMATIC S7-1200 CPU 1212C
9  [SVC-COMMISSION] PLC and HMI Commissioning service
7  [SVC-HMI-PROG] HMI Design and Programming
6  [SVC-PLC-PROG] PLC Programming and Configuration
8  [SVC-SCADA] SCADA Development
5  [VFD-OMR-MX2] Omron MX2 Variable Frequency Drive
4  [VFD-SIE-V20] Siemens SINAMICS V20
10 Install PLC combo
11 Install VFD + Item combo
```

Product yang paling sering digunakan untuk testing:

```text
product_id = 2
[PLC-SIE-1212C] Siemens SIMATIC S7-1200 CPU 1212C
type = consu
active = True
UoM = Units
```

---

# 7. Partner / Customer / Vendor

Partner aktif yang sudah diverifikasi:

```text
ID 3   Administrator
ID 9   Dapiw
ID 1   My Company
ID 6   PT ABC Manufacturing
ID 13  PT Global Indonesia
ID 7   PT Maju Jaya Steel
ID 11  PT Supplier Elektronik Indonesia
ID 14  PT Supplier Elektronik Indonesia 2
ID 8   PT XYZ Food Industry
ID 10  john doe
```

Rank:

```text
ID 13  PT Global Indonesia
customer_rank = 0
supplier_rank = 1

ID 14  PT Supplier Elektronik Indonesia 2
customer_rank = 0
supplier_rank = 1

ID 8   PT XYZ Food Industry
customer_rank = 1
supplier_rank = 0
```

Partner lain sebagian besar:

```text
customer_rank = 0
supplier_rank = 0
```

## Temuan penting tentang partner

Awalnya dibuat beberapa company melalui Contacts.

Kemudian karena company tersebut tidak muncul ketika memilih Customer/Vendor pada menu Sales/Purchase, dibuat lagi company melalui:

- Purchase → Vendors
- Sales → Customers

Hal ini menyebabkan duplicate partner.

Contoh:

```text
ID 11
PT Supplier Elektronik Indonesia
supplier_rank = 0

ID 14
PT Supplier Elektronik Indonesia 2
supplier_rank = 1
```

Kesimpulan sementara:

- Satu `res.partner` sebenarnya dapat berfungsi sebagai Customer dan Vendor sekaligus.
- Tidak seharusnya membuat duplicate company hanya untuk menjadikannya Customer/Vendor.
- `supplier_rank` dan `customer_rank` pada database ini bukan computed field.

Pengecekan:

```python
env['res.partner']._fields['supplier_rank'].compute
# None

env['res.partner']._fields['customer_rank'].compute
# None
```

Namun masalah rank **belum dianggap sebagai penyebab HTTP 500**, karena Receipt, Delivery, dan Internal Transfer semuanya gagal.

---

# 8. Locations

Location aktif yang sudah ditemukan:

```text
2   Customers                  customer
11  Inventory adjustment       inventory
12  Production                 production
1   Vendors                    supplier
4   WH                         view
19  WH-2                       view
20  WH-2/Stock                 internal
25  WH/Scrap                   inventory
5   WH/Stock                   internal
```

Location yang digunakan untuk testing:

```text
WH/Stock       = 5
WH-2/Stock     = 20
Vendors        = 1
Customers      = 2
WH/Scrap       = 25
```

---

# 9. Testing API yang Sudah Dilakukan

## 9.1 GET Stock Pickings

Request:

```bash
curl -i -X GET "${ODOO_URL}/api/hermes/stock-pickings" \
  -H "Authorization: Bearer ${ODOO_API_KEY}"
```

Hasil:

```text
HTTP/1.1 200 OK
```

Berhasil.

---

## 9.2 GET Stock Pickings dengan pagination

```bash
curl -i -X GET "${ODOO_URL}/api/hermes/stock-pickings?page=1&limit=10" \
  -H "Authorization: Bearer ${ODOO_API_KEY}"
```

Hasil:

```text
HTTP/1.1 200 OK
```

Berhasil.

---

## 9.3 GET Single Stock Picking

Contoh:

```bash
curl -i -X GET "${ODOO_URL}/api/hermes/stock-pickings/1" \
  -H "Authorization: Bearer ${ODOO_API_KEY}"
```

Hasil:

```text
HTTP/1.1 200 OK
```

Berhasil.

---

# 10. Stock Receipt — GAGAL

Request:

```bash
curl -i -X POST "${ODOO_URL}/api/hermes/stock-receipts" \
  -H "Authorization: Bearer ${ODOO_API_KEY}" \
  -H "Content-Type: application/json" \
  -d '{
    "partner_id": 14,
    "lines": [
      {
        "product_id": 2,
        "quantity": 1
      }
    ]
  }'
```

Hasil:

```text
HTTP/1.1 500 INTERNAL SERVER ERROR
```

Response:

```json
{
  "success": false,
  "error": "Failed to create stock receipt"
}
```

Partner 14 memang supplier:

```text
PT Supplier Elektronik Indonesia 2
supplier_rank = 1
```

Jadi kegagalan belum dapat disalahkan ke supplier rank.

---

# 11. Stock Delivery — GAGAL

Request:

```bash
curl -i -X POST "${ODOO_URL}/api/hermes/stock-deliveries" \
  -H "Authorization: Bearer ${ODOO_API_KEY}" \
  -H "Content-Type: application/json" \
  -d '{
    "partner_id": 8,
    "lines": [
      {
        "product_id": 2,
        "quantity": 1
      }
    ]
  }'
```

Hasil:

```text
HTTP/1.1 500 INTERNAL SERVER ERROR
```

Response:

```json
{
  "success": false,
  "error": "Failed to create stock delivery"
}
```

Partner 8:

```text
PT XYZ Food Industry
customer_rank = 1
```

Jadi customer juga valid.

---

# 12. Internal Transfer — GAGAL

Request:

```bash
curl -i -X POST "${ODOO_URL}/api/hermes/stock-transfers" \
  -H "Authorization: Bearer ${ODOO_API_KEY}" \
  -H "Content-Type: application/json" \
  -d '{
    "source_location_id": 5,
    "destination_location_id": 20,
    "lines": [
      {
        "product_id": 2,
        "quantity": 1
      }
    ]
  }'
```

Hasil:

```text
HTTP/1.1 500 INTERNAL SERVER ERROR
```

Response:

```json
{
  "success": false,
  "error": "Failed to create internal transfer"
}
```

Karena internal transfer tidak membutuhkan customer/vendor, kegagalan ini semakin memperkuat bahwa masalah kemungkinan berada pada **logic bersama `_create_picking()` atau proses stock picking/move setelahnya**.

---

# 13. Assign / Validate / Cancel

Sempat dicoba menggunakan:

```text
picking_id = 15
```

Hasil semuanya:

```text
HTTP 404
Stock picking not found
```

Penting:

`15` yang terlihat pada data Stock Adjustments adalah **ID stock adjustment/move**, bukan berarti stock picking ID 15.

Jadi test ini belum valid untuk menyimpulkan function assign/validate/cancel bermasalah.

---

# 14. GET Stock Adjustments — BERHASIL

Request:

```bash
curl -i -X GET "${ODOO_URL}/api/hermes/stock-adjustments" \
  -H "Authorization: Bearer ${ODOO_API_KEY}"
```

Hasil:

```text
HTTP/1.1 200 OK
```

Response menunjukkan:

```text
total = 8
```

Contoh:

```text
Product Quantity Confirmed (Administrator)
product_id = 2
quantity = 0
source = WH/Stock
destination = Inventory adjustment
state = done
```

Ini menunjukkan endpoint stock adjustment bekerja.

---

# 15. Stock Scrap — Payload Pertama Kurang

Request pertama:

```bash
curl -i -X POST "${ODOO_URL}/api/hermes/stock-scraps" \
  -H "Authorization: Bearer ${ODOO_API_KEY}" \
  -H "Content-Type: application/json" \
  -d '{
    "product_id": 2,
    "location_id": 5,
    "quantity": 1
  }'
```

Hasil:

```text
HTTP/1.1 400 BAD REQUEST
```

Response:

```json
{
  "success": false,
  "error": "product_id, location_id, quantity and scrap_location_id are required"
}
```

Artinya endpoint berfungsi dan validasi payload berjalan.

Parameter yang kurang:

```text
scrap_location_id
```

Location scrap yang sudah ditemukan:

```text
25 = WH/Scrap
```

Belum dilakukan test POST scrap dengan payload lengkap setelah error tersebut.

---

# 16. GET Stock Scraps — BERHASIL

Request:

```bash
curl -i -X GET "${ODOO_URL}/api/hermes/stock-scraps" \
  -H "Authorization: Bearer ${ODOO_API_KEY}"
```

Hasil:

```text
HTTP/1.1 200 OK
```

Data yang sudah ada:

```json
{
  "id": 1,
  "name": "SP/00001",
  "product_id": 2,
  "product_name": "[PLC-SIE-1212C] Siemens SIMATIC S7-1200 CPU 1212C",
  "quantity": 1.0,
  "uom": "Units",
  "source_location": [5, "WH/Stock"],
  "scrap_location": [25, "WH/Scrap"],
  "state": "done",
  "origin": "Testing scrap - damaged product",
  "company": [1, "My Company"]
}
```

Jadi scrap yang sudah pernah dibuat di Odoo memang ada.

---

# 17. Ringkasan Status Saat Ini

| Component | Status |
|---|---|
| GET stock pickings | OK |
| GET single picking | OK |
| GET stock adjustments | OK |
| GET stock scraps | OK |
| Stock receipt creation | **500** |
| Stock delivery creation | **500** |
| Internal transfer creation | **500** |
| Assign picking | Belum valid dites |
| Validate picking | Belum valid dites |
| Cancel picking | Belum valid dites |
| Stock scrap creation | Validasi berjalan, payload perlu dilengkapi |
| Partner API | Sudah pernah dibuat/dicek |
| Product data | Sudah tersedia |
| Location data | Sudah tersedia |
| Picking type data | Sudah tersedia |

---

# 18. STUCK POINT UTAMA

Saat ini project **stuck pada proses CREATE stock picking**.

Tiga operation yang berbeda semuanya gagal:

```text
Receipt       → 500
Delivery      → 500
Internal      → 500
```

Ketiganya menggunakan function:

```python
_create_picking(operation_type, payload)
```

di:

```text
stock_operations.py
line 299
```

Karena ketiganya gagal, `_create_picking()` menjadi titik investigasi utama.

Kemungkinan area masalah:

```text
_create_picking()
    ↓
Picking Type lookup
    ↓
Source / Destination Location
    ↓
Partner validation
    ↓
Product validation
    ↓
stock.picking.create()
    ↓
stock.move creation
    ↓
action_confirm()
    ↓
action_assign()
    ↓
validation / state transition
```

Belum boleh menyimpulkan titik pastinya sebelum traceback atau kode lengkap `_create_picking()` diperiksa.

---

# 19. Log yang Sudah Didapat

Request berhasil tercatat di Odoo:

```text
15:25:30 POST /api/hermes/stock-receipts 500
15:25:48 POST /api/hermes/stock-deliveries 500
15:26:22 POST /api/hermes/stock-transfers 500
15:26:29 POST /api/hermes/stock-pickings/15/assign 404
15:26:32 POST /api/hermes/stock-pickings/15/validate 404
15:26:36 POST /api/hermes/stock-pickings/15/cancel 404
15:26:40 GET /api/hermes/stock-adjustments 200
15:26:58 POST /api/hermes/stock-scraps 400
15:27:02 GET /api/hermes/stock-scraps 200
```

Masalahnya: log yang terlihat sejauh ini hanya menampilkan HTTP status, belum menampilkan traceback Python yang menjelaskan penyebab internal `500`.

---

# 20. Langkah Debugging Berikutnya

## Step 1 — Ambil traceback

Jalankan:

```bash
docker logs --since 30m odoo 2>&1 | grep -n -A 35 -B 10 -E "Traceback|ERROR|Exception|Failed to create stock"
```

Jika belum ada traceback, perlu cek bagaimana exception ditangani oleh controller.

---

## Step 2 — Inspect `_create_picking()`

Command:

```bash
sed -n '299,581p' \
odoo/addons/custom/ai_automation/controllers/stock_operations.py
```

Function ini adalah prioritas utama untuk diperiksa.

---

## Step 3 — Inspect endpoint create

```bash
sed -n '582,660p' \
odoo/addons/custom/ai_automation/controllers/stock_operations.py
```

Tujuan:

- melihat payload yang diteruskan;
- melihat `operation_type`;
- melihat bagaimana exception ditangkap;
- memastikan Receipt/Delivery/Transfer memang semuanya masuk ke `_create_picking()`.

---

## Step 4 — Inspect Scrap

```bash
sed -n '1094,1314p' \
odoo/addons/custom/ai_automation/controllers/stock_operations.py
```

Setelah create picking selesai diperbaiki, lanjut validasi Scrap.

---

# 21. Prinsip Debugging yang Digunakan

Jangan langsung mengubah banyak kode.

Urutan debugging:

```text
1. Pastikan endpoint terpanggil
        ↓
2. Pastikan payload diterima
        ↓
3. Pastikan picking type ditemukan
        ↓
4. Pastikan partner valid
        ↓
5. Pastikan source/destination valid
        ↓
6. Pastikan product valid
        ↓
7. Test stock.picking.create()
        ↓
8. Test stock.move creation
        ↓
9. Test action_confirm()
        ↓
10. Test action_assign()
        ↓
11. Test validate
```

Dengan cara ini kita dapat mengetahui **exactly di langkah mana Odoo gagal**.

---

# 22. Catatan Penting

Jangan menganggap:

```text
HTTP 500 = supplier/customer bermasalah
```

Karena:

- Receipt gagal dengan supplier valid.
- Delivery gagal dengan customer valid.
- Internal Transfer juga gagal tanpa partner.
- GET endpoints berhasil.
- Product valid.
- Location tersedia.
- Picking type tersedia.

Maka hipotesis paling kuat saat ini adalah **masalah pada proses pembuatan stock picking/move di `_create_picking()` atau exception handling yang menyembunyikan error asli**.

