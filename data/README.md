# Kemora Chemicals: source data (fictional)

All companies, people and numbers are invented for practice. Delivered 3 Dec 2026: files 01–11 and 13.
Files 12 (contract PDFs), 14 (claims), 15 (benchmarks), 16 (tender), 17 (notes) and 18 (RAG questions) come with their modules.

| # | File | How to read it |
|---|---|---|
| 01 | sap_my/po_lines.csv | Comma, UTF-8. Net Price is per "Price Unit" units (1 or 1,000). Currency MYR. Dates YYYY-MM-DD. |
| 02 | sap_my/invoices.csv | Comma, UTF-8. Amount in MYR. Empty Purchasing Doc. = direct invoice. Negative Quantity = credit note. |
| 03 | sap_my/vendor_master.csv, material_master.csv | Comma, UTF-8. |
| 04 | sap_th/po_history.csv | Semicolon, UTF-8 with BOM (encoding='utf-8-sig'). SAP field names: EBELN PO, EBELP item, BEDAT PO date, WERKS plant, LIFNR vendor, NAME1 vendor name, MATNR material, TXZ01 short text, MENGE quantity, MEINS unit (TO tonne, KG, ST piece, EA each), NETPR net price, PEINH price unit, WAERS currency, KONNR contract, BELNR invoice document, BUDAT invoice posting date, DMBTR invoice amount. Dates DD.MM.YYYY. Numbers use thousands separators ("1,234.50"). One row = one invoice for a PO line. |
| 05 | sap_th/lfa1_vendor.csv, makt_material.csv | Semicolon, UTF-8 with BOM. Some names in Thai script. Numbers keep leading zeros (read as text). |
| 06 | local_erp/penang_purchases.xlsx | Two sheets (2025, 2026). Date is an Excel date number (days since 1899-12-30). Qty in the unit shown (kg, pcs, box, trip, lot). Amount in MYR. |
| 07 | master/plants.csv | Plant, system, local currency. |
| 08 | master/category_taxonomy.csv | Target categories, 3 levels. |
| 09 | master/fx_rates_monthly.csv | 1 unit of currency = rate_to_eur EUR, monthly average. |
| 10 | master/supplier_qualification.csv | Approved suppliers per material and supplier segment. |
| 11 | contracts/contract_register.xlsx | One row per contract. See "Adjustment Rule" for index-linked prices. |
| 13 | market/index_monthly.csv | Long format: month, index_code, value. |
