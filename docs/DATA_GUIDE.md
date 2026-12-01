# DATA GUIDE (live profile)

Generated: `2026-11-30T09:36:27.642328+00:00` · hash `910f0e23ab2cc499`

## Overview

- Database: `sqlintern_database` · login `sqlserverintern` (password never logged)
- User tables: **198** · views: **0** · approx rows: **94430**
- Deep content profile on top **63** tables (config `PROFILE_DEEP_TOP_N=40`).
- Meanings and glossary entries marked **(guess — verify)**.

## Access & permissions

| Field | Value |
|-------|-------|
| database_name | sqlintern_database |
| login_name | sqlserverintern |
| user_name | dbo |
| product_version | 12.0.2000.8 |
| edition | SQL Azure |
| collation | SQL_Latin1_General_CP1_CI_AS |
| database_roles | ['db_owner'] |
| size | {'used_mb': Decimal('452.695312'), 'allocated_mb': Decimal('904.000000')} |
| permission_probes | `{'sys_tables': 'ok', 'dm_db_partition_stats': 'ok', 'sys_foreign_keys': 'ok', 'information_schema': 'ok'}` |
| appears_read_only_role | False |

## Schemas & tables

### Counts by schema
- `Email`: 1 objects
- `Email_Automation`: 2 objects
- `FMCG_data`: 6 objects
- `Intellitag_data`: 11 objects
- `Unified_email`: 3 objects
- `Updated_email_dupoint`: 7 objects
- `ase`: 10 objects
- `bing`: 2 objects
- `dbo`: 106 objects
- `di`: 14 objects
- `dupoint_email_data`: 12 objects
- `ecommerce`: 1 objects
- `mars`: 9 objects
- `mars_simulator`: 1 objects
- `northern_trust_data`: 4 objects
- `powerbi_audit`: 1 objects
- `retail`: 7 objects
- `test_vectorSupport`: 1 objects

Empty tables (53): `dbo.bing.Copilot_User_Data`, `dbo.bing.User_Activity_Log`, `dbo.dupoint_email_data.Customer_info`, `dbo.dupoint_email_data.Customer_stock`, `dbo.dupoint_email_data.Distributor_Orders`, `dbo.dupoint_email_data.Distributor_Products`, `dbo.dupoint_email_data.Distributors`, `dbo.dupoint_email_data.Invoices`, `dbo.dupoint_email_data.Orders`, `dbo.dupoint_email_data.Payments`, `dbo.dupoint_email_data.Product_Pricing_History`, `dbo.dupoint_email_data.Products`, `dbo.dupoint_email_data.Shipment_Tracking`, `dbo.dupoint_email_data.Shipments`, `dbo.Email.promotional_table`, `dbo.Email_Automation.Distributor_Orders`, `dbo.Email_Automation.Distributors`, `dbo.FMCG_data.invoice_info`, `dbo.FMCG_data.orders_info`, `dbo.FMCG_data.Payment_info`, `dbo.FMCG_data.product_info`, `dbo.FMCG_data.products_infor`, `dbo.FMCG_data.shipment_info`, `dbo.Intellitag_data.Customer_stock`, `dbo.Intellitag_data.Distributor_Orders`, `dbo.Intellitag_data.Distributor_Products`, `dbo.Intellitag_data.Distributors`, `dbo.Intellitag_data.Invoices`, `dbo.Intellitag_data.mohit`, `dbo.Intellitag_data.Orders`, `dbo.Intellitag_data.Payments`, `dbo.Intellitag_data.Product_Pricing_History`, `dbo.Intellitag_data.Products`, `dbo.Intellitag_data.Shipment_Tracking`, `dbo.Intellitag_data.Shipments`, `dbo.ProductReviews`, `dbo.retail.procurement_tables`, `dbo.retail.supplier_procurement`, `dbo.test_vector_support.FoodReviews`, `dbo.test_vectorSupport.FoodReviews` …

### Clone / duplicate column signatures
- Likely main `ase.assumptions` among `ase.assumptions`(11), `dbo.GCC_Hackathon_assumptions (1)`(11) — (guess — verify) highest row_count treated as main
- Likely main `ase.client_revenue_monthly` among `ase.client_revenue_monthly`(519), `dbo.GCC_Hackathon_client_revenue_monthly (1)`(519) — (guess — verify) highest row_count treated as main
- Likely main `ase.clients` among `ase.clients`(12), `dbo.GCC_Hackathon_clients`(12) — (guess — verify) highest row_count treated as main
- Likely main `ase.commercial_monthly` among `ase.commercial_monthly`(120), `dbo.GCC_Hackathon_commercial_monthly`(120) — (guess — verify) highest row_count treated as main
- Likely main `ase.contract_projects` among `ase.contract_projects`(264), `dbo.GCC_Hackathon_contract_projects`(264) — (guess — verify) highest row_count treated as main
- Likely main `ase.contracts` among `ase.contracts`(32), `dbo.GCC_Hackathon_contracts (1)`(32) — (guess — verify) highest row_count treated as main
- Likely main `ase.customer_monthly` among `ase.customer_monthly`(259), `dbo.GCC_Hackathon_customer_monthly`(259) — (guess — verify) highest row_count treated as main
- Likely main `ase.employee_profile` among `ase.employee_profile`(100), `dbo.GCC_Hackathon_employee_profile`(100) — (guess — verify) highest row_count treated as main
- Likely main `ase.project_skill_demand` among `ase.project_skill_demand`(661), `dbo.GCC_Hackathon_project_skill_demand`(661) — (guess — verify) highest row_count treated as main
- Likely main `ase.service_lines` among `ase.service_lines`(7), `dbo.GCC_Hackathon_service_lines`(7) — (guess — verify) highest row_count treated as main
- Likely main `bing.Copilot_User_Data` among `bing.Copilot_User_Data`(20), `dbo.bing.Copilot_User_Data`(0) — (guess — verify) highest row_count treated as main
- Likely main `bing.User_Activity_Log` among `bing.User_Activity_Log`(43), `dbo.bing.User_Activity_Log`(0) — (guess — verify) highest row_count treated as main
- Likely main `dupoint_email_data.Customer_info` among `dupoint_email_data.Customer_info`(20), `Updated_email_dupoint.Customer_info`(20), `dbo.dupoint_email_data.Customer_info`(0), `dbo.Updated_email_dupoint.Customer_info`(0) — (guess — verify) highest row_count treated as main
- Likely main `Intellitag_data.Customer_stock` among `Intellitag_data.Customer_stock`(18), `dupoint_email_data.Customer_stock`(17), `dbo.dupoint_email_data.Customer_stock`(0), `dbo.Intellitag_data.Customer_stock`(0) — (guess — verify) highest row_count treated as main
- Likely main `Intellitag_data.Distributor_Orders` among `Intellitag_data.Distributor_Orders`(10), `dupoint_email_data.Distributor_Orders`(5), `Email_Automation.Distributor_Orders`(5), `dbo.dupoint_email_data.Distributor_Orders`(0), `dbo.Intellitag_data.Distributor_Orders`(0), `dbo.Intellitag_data.mohit`(0) — (guess — verify) highest row_count treated as main
- Likely main `Intellitag_data.Distributor_Products` among `Intellitag_data.Distributor_Products`(20), `dupoint_email_data.Distributor_Products`(10), `dbo.dupoint_email_data.Distributor_Products`(0), `dbo.Intellitag_data.Distributor_Products`(0) — (guess — verify) highest row_count treated as main
- Likely main `dupoint_email_data.Distributors` among `dupoint_email_data.Distributors`(5), `Email_Automation.Distributors`(5), `Intellitag_data.Distributors`(5), `dbo.dupoint_email_data.Distributors`(0), `dbo.Intellitag_data.Distributors`(0) — (guess — verify) highest row_count treated as main
- Likely main `dupoint_email_data.Invoices` among `dupoint_email_data.Invoices`(20), `Updated_email_dupoint.Invoices`(20), `dbo.dupoint_email_data.Invoices`(0), `dbo.Updated_email_dupoint.Invoices`(0) — (guess — verify) highest row_count treated as main
- Likely main `dbo.dupoint_email_data.Orders` among `dbo.dupoint_email_data.Orders`(0), `dbo.Updated_email_dupoint.Orders`(0) — (guess — verify) highest row_count treated as main
- Likely main `dupoint_email_data.Payments` among `dupoint_email_data.Payments`(20), `Updated_email_dupoint.Payments`(20), `dbo.dupoint_email_data.Payments`(0), `dbo.Intellitag_data.Payments`(0), `dbo.Updated_email_dupoint.Payments`(0) — (guess — verify) highest row_count treated as main
- Likely main `Intellitag_data.Product_Pricing_History` among `Intellitag_data.Product_Pricing_History`(10), `dupoint_email_data.Product_Pricing_History`(5), `dbo.dupoint_email_data.Product_Pricing_History`(0), `dbo.Intellitag_data.Product_Pricing_History`(0) — (guess — verify) highest row_count treated as main
- Likely main `Intellitag_data.Products` among `Intellitag_data.Products`(10), `dupoint_email_data.Products`(5), `Updated_email_dupoint.Products`(5), `dbo.dupoint_email_data.Products`(0), `dbo.Intellitag_data.Products`(0), `dbo.Updated_email_dupoint.Products`(0) — (guess — verify) highest row_count treated as main
- Likely main `Intellitag_data.Shipment_Tracking` among `Intellitag_data.Shipment_Tracking`(10), `dupoint_email_data.Shipment_Tracking`(5), `dbo.dupoint_email_data.Shipment_Tracking`(0), `dbo.Intellitag_data.Shipment_Tracking`(0) — (guess — verify) highest row_count treated as main
- Likely main `dupoint_email_data.Shipments` among `dupoint_email_data.Shipments`(20), `Intellitag_data.Shipments`(20), `Updated_email_dupoint.Shipments`(20), `dbo.dupoint_email_data.Shipments`(0), `dbo.Updated_email_dupoint.Shipments`(0) — (guess — verify) highest row_count treated as main
- Likely main `dbo.Email.promotional_table` among `dbo.Email.promotional_table`(0), `Email.promotional_table`(0) — (guess — verify) highest row_count treated as main
- Likely main `Intellitag_data.Invoices` among `Intellitag_data.Invoices`(20), `dbo.FMCG_data.invoice_info`(0), `dbo.Intellitag_data.Invoices`(0) — (guess — verify) highest row_count treated as main
- Likely main `FMCG_data.Product_info` among `FMCG_data.Product_info`(21), `FMCG_data.products_infor`(21), `dbo.FMCG_data.product_info`(0), `dbo.FMCG_data.products_infor`(0) — (guess — verify) highest row_count treated as main
- Likely main `FMCG_data.shipment_info` among `FMCG_data.shipment_info`(21), `dbo.FMCG_data.shipment_info`(0) — (guess — verify) highest row_count treated as main
- Likely main `dbo.HRs6` among `dbo.HRs6`(322), `dbo.HRs`(133), `dbo.HRs4`(60), `dbo.HRs3`(23), `dbo.HRs5`(23) — (guess — verify) highest row_count treated as main
- Likely main `retail.procurement_tables` among `retail.procurement_tables`(249), `dbo.retail.procurement_tables`(0) — (guess — verify) highest row_count treated as main
- Likely main `retail.supplier_procurement` among `retail.supplier_procurement`(4), `dbo.retail.supplier_procurement`(0) — (guess — verify) highest row_count treated as main
- Likely main `dbo.test_vector_support.FoodReviews` among `dbo.test_vector_support.FoodReviews`(0), `dbo.test_vectorSupport.FoodReviews`(0) — (guess — verify) highest row_count treated as main
- Likely main `Unified_email.orders` among `Unified_email.orders`(200), `dbo.Unified_email.orders`(0) — (guess — verify) highest row_count treated as main
- Likely main `Unified_email.payments` among `Unified_email.payments`(200), `dbo.Unified_email.payments`(0) — (guess — verify) highest row_count treated as main
- Likely main `Unified_email.shipment` among `Unified_email.shipment`(200), `dbo.Unified_email.shipment`(0) — (guess — verify) highest row_count treated as main
- Likely main `dupoint_email_data.Orders` among `dupoint_email_data.Orders`(20), `Updated_email_dupoint.Orders`(20) — (guess — verify) highest row_count treated as main
- Likely main `powerbi_audit.PowerBIActivityLogs` among `powerbi_audit.PowerBIActivityLogs`(2016), `Updated_email_dupoint.PowerBI_Audit`(0) — (guess — verify) highest row_count treated as main

### `dbo.HealthcareData`

- **Purpose:** Business entity related to 'HealthcareData' (55500 rows) (guess — verify)
- **One row:** One row ≈ one HealthcareData record (guess — verify)
- **Rows (approx):** 55500
- **Columns:** 15
- **Date range (sample):** 2019-05-16 00:00:00 → 2024-05-21 00:00:00
- **PK:** (none detected)

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| Name | nvarchar | dimension (guess — verify) | (guess — verify) | - | B****; L****; D****; a****; a**** |
| Age | int | numeric (guess — verify) | (guess — verify) | - | 30; 62; 76; 28; 43 |
| Gender | nvarchar | attribute (guess — verify) | (guess — verify) | - | Male; Male; Female; Female; Female |
| Blood Type | nvarchar | dimension (guess — verify) | (guess — verify) | - | B-; A+; A-; O+; AB+ |
| Medical Condition | nvarchar | attribute (guess — verify) | (guess — verify) | - | Cancer; Obesity; Obesity; Diabetes; Cancer |
| Date of Admission | date | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| Doctor | nvarchar | attribute (guess — verify) | (guess — verify) | - | Matthew Smith; Samantha Davies; Tiffany Mitchell; Kevin Well |
| Hospital | nvarchar | attribute (guess — verify) | (guess — verify) | - | Sons and Miller; Kim Inc; Cook PLC; Hernandez Rogers and Van |
| Insurance Provider | nvarchar | attribute (guess — verify) | (guess — verify) | - | Blue Cross; Medicare; Aetna; Medicare; Aetna |
| Billing Amount | float | measure/amount (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| Room Number | int | numeric (guess — verify) | (guess — verify) | - | 328; 265; 205; 450; 458 |
| Admission Type | nvarchar | dimension (guess — verify) | (guess — verify) | - | Urgent; Emergency; Emergency; Elective; Urgent |
| Discharge Date | date | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| Medication | nvarchar | attribute (guess — verify) | (guess — verify) | - | Paracetamol; Ibuprofen; Aspirin; Ibuprofen; Penicillin |
| Test Results | nvarchar | attribute (guess — verify) | (guess — verify) | - | Normal; Inconclusive; Normal; Abnormal; Abnormal |

Example questions:
- How many rows are in dbo.HealthcareData?
- What is the date range of dbo.HealthcareData?
- Show top values for a categorical column in dbo.HealthcareData
- Sum of a numeric measure in dbo.HealthcareData (if any)
- List distinct dimension values from dbo.HealthcareData

### `test_vectorSupport.FoodReviews`

- **Purpose:** Business entity related to 'FoodReviews' (10000 rows) (guess — verify)
- **One row:** One row ≈ one FoodReview record (guess — verify)
- **Rows (approx):** 10000
- **Columns:** 10
- **PK:** (none detected)

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| Id | bigint | id/code (guess — verify) | (guess — verify) | - | 1268; 1269; 1270; 1271; 1272 |
| Time | bigint | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| ProductId | varchar | id/code (guess — verify) | (guess — verify) | - | B000LKZTSC; B000LKZTSC; B000LKZTSC; B000LKZTSC; **** |
| UserId | varchar | id/code (guess — verify) | (guess — verify) | - | A2IEI64V5JUHCF; A19AJYWSXCFYBY; A2YXK01X9CDYGH; A2SJ5U8LJCV1 |
| Score | bigint | numeric (guess — verify) | (guess — verify) | - | 5; 5; 5; 5; 5 |
| Summary | varchar | attribute (guess — verify) | (guess — verify) | - | Lifesaver!; Great tasting tea for Cold & Flu; A Healing Tea; |
| Text | varchar | attribute (guess — verify) | (guess — verify) | - | Anytime I have started to get even the slightest sore throat |
| combined | varchar | attribute (guess — verify) | (guess — verify) | - | Title: Lifesaver!; Content: Anytime I have started to get ev |
| vector | varchar | attribute (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| VectorBinary | vector | attribute (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |

Example questions:
- How many rows are in test_vectorSupport.FoodReviews?
- What is the date range of test_vectorSupport.FoodReviews?
- Show top values for a categorical column in test_vectorSupport.FoodReviews
- Sum of a numeric measure in test_vectorSupport.FoodReviews (if any)
- List distinct dimension values from test_vectorSupport.FoodReviews

### `mars.Mars_Sales_Data`

- **Purpose:** Business entity related to 'Mars_Sales_Data' (3315 rows) (guess — verify)
- **One row:** One row ≈ one Mars_Sales_Data record (guess — verify)
- **Rows (approx):** 3315
- **Columns:** 20
- **Date range (sample):** 2025-10-01 00:00:00 → 2026-10-10 00:00:00
- **PK:** (none detected)

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| Date | datetime | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| Store_Name | varchar | dimension (guess — verify) | (guess — verify) | - | More Supermarket; Urban Grocery; Urban Grocery; More Superma |
| Region | varchar | dimension (guess — verify) | (guess — verify) | - | West; South; West; North; North |
| City | varchar | attribute (guess — verify) | (guess — verify) | - | Bangalore; Chennai; Bangalore; Mumbai; Mumbai |
| Product_Name | varchar | dimension (guess — verify) | (guess — verify) | - | Snickers Standard Bar; Twix; Maltesers Standard Box; M&Ms Ch |
| Order_ID | varchar | id/code (guess — verify) | (guess — verify) | - | O10000; O10001; O10002; O10003; O10004 |
| Order_Status | varchar | dimension (guess — verify) | (guess — verify) | - | Delivered; Delivered; Delivered; Pending; Placed |
| Ordered_Qty | bigint | measure/quantity (guess — verify) | (guess — verify) | - | 44; 45; 193; 93; 72 |
| Delivered_Qty | bigint | measure/quantity (guess — verify) | (guess — verify) | - | 44; 45; 108; 93; 72 |
| MRP | float | numeric (guess — verify) | (guess — verify) | - | 109.0; 77.15; 37.82; 87.52; 57.99 |
| Selling_Price | float | measure/amount (guess — verify) | (guess — verify) | - | 101.81; 69.05; 33.85; 81.83; 52.65 |
| Discount (%) | float | measure/quantity (guess — verify) | (guess — verify) | - | 6.6; 10.5; 10.5; 6.5; 9.2 |
| Discount_Amount | float | measure/amount (guess — verify) | (guess — verify) | - | 7.19; 8.1; 3.97; 5.69; 5.34 |
| Total_Sales_Value | float | measure/amount (guess — verify) | (guess — verify) | - | 4479.64; 3107.25; 3655.8; 7610.19; 3790.8 |
| Estimated_Delivery | datetime | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| Actual_Delivery | datetime | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| Current_Stock | bigint | numeric (guess — verify) | (guess — verify) | - | 55; 168; 336; 288; 362 |
| Out_Of_Stock | varchar | attribute (guess — verify) | (guess — verify) | - | No; No; No; No; No |
| Expiry_Date | datetime | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| Delivery Status | varchar | dimension (guess — verify) | (guess — verify) | - | Delayed; On-Time; Delayed; On-Time; Delayed |

Example questions:
- How many rows are in mars.Mars_Sales_Data?
- What is the date range of mars.Mars_Sales_Data?
- Show top values for a categorical column in mars.Mars_Sales_Data
- Sum of a numeric measure in mars.Mars_Sales_Data (if any)
- List distinct dimension values from mars.Mars_Sales_Data

### `ecommerce.user_table`

- **Purpose:** Business entity related to 'user_table' (3000 rows) (guess — verify)
- **One row:** One row ≈ one user_table record (guess — verify)
- **Rows (approx):** 3000
- **Columns:** 6
- **PK:** (none detected)

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| user_id | bigint | id/code (guess — verify) | (guess — verify) | - | 1; 2; 3; 4; 5 |
| username | varchar | dimension (guess — verify) | (guess — verify) | - | john_doe; jane_smith; bob_brown; john_doe; jane_smith |
| email | varchar | attribute (guess — verify) | (guess — verify) | ;PII:email | ****; ****; ****; ****; **** |
| password_hash | varchar | attribute (guess — verify) | (guess — verify) | - | hash1; hash2; hash3; hash1; hash2 |
| created_at | varchar | date (guess — verify) | (guess — verify) | dates_stored_as_text | ****; ****; ****; ****; **** |
| updated_at | varchar | date (guess — verify) | (guess — verify) | dates_stored_as_text | ****; ****; ****; ****; **** |

Example questions:
- How many rows are in ecommerce.user_table?
- What is the date range of ecommerce.user_table?
- Show top values for a categorical column in ecommerce.user_table
- Sum of a numeric measure in ecommerce.user_table (if any)
- List distinct dimension values from ecommerce.user_table

### `powerbi_audit.PowerBIActivityLogs`

- **Purpose:** Business entity related to 'PowerBIActivityLogs' (2016 rows) (guess — verify)
- **One row:** One row ≈ one PowerBIActivityLog record (guess — verify)
- **Rows (approx):** 2016
- **Columns:** 16
- **Date range (sample):** 2025-11-10 00:00:00 → 2025-11-10 17:39:43
- **PK:** (none detected)

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| CreationTime | nvarchar | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| CreationTime_UTC | datetime2 | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| Hour_UTC | datetime2 | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| Date_UTC | date | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| User | nvarchar | attribute (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| Activity_std | nvarchar | attribute (guess — verify) | (guess — verify) | - | GetGoal; GetGoal; GetGoal; GetGoal; GetGoal |
| Activity | nvarchar | attribute (guess — verify) | (guess — verify) | - | GetGoal; GetGoal; GetGoal; GetGoal; GetGoal |
| Operation | nvarchar | attribute (guess — verify) | (guess — verify) | - | GetGoal; GetGoal; GetGoal; GetGoal; GetGoal |
| Status | nvarchar | dimension (guess — verify) | (guess — verify) | - | Success; Success; Success; Success; Success |
| Workspace | nvarchar | attribute (guess — verify) | (guess — verify) | - | PBI Comparison Tool; PBI Comparison Tool; PBI Comparison Too |
| Report | nvarchar | attribute (guess — verify) | (guess — verify) | - | Affine Org Utilization Report; Affine Org Utilization Report |
| Dashboard | nvarchar | attribute (guess — verify) | (guess — verify) | - |  |
| ClientIP | nvarchar | attribute (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| Workload | nvarchar | attribute (guess — verify) | (guess — verify) | - | PowerBI; PowerBI; PowerBI; PowerBI; PowerBI |
| Id | nvarchar | id/code (guess — verify) | (guess — verify) | - | cb0633b4-544e-46e9-aff3-6c131a2a1ec7; 424b2bb2-f2ad-400e-b98 |
| ObjectDisplayName | nvarchar | dimension (guess — verify) | (guess — verify) | - |  |

Example questions:
- How many rows are in powerbi_audit.PowerBIActivityLogs?
- What is the date range of powerbi_audit.PowerBIActivityLogs?
- Show top values for a categorical column in powerbi_audit.PowerBIActivityLogs
- Sum of a numeric measure in powerbi_audit.PowerBIActivityLogs (if any)
- List distinct dimension values from powerbi_audit.PowerBIActivityLogs

### `mars.shelf_sku_daily`

- **Purpose:** Business entity related to 'shelf_sku_daily' (1861 rows) (guess — verify)
- **One row:** One row ≈ one shelf_sku_daily record (guess — verify)
- **Rows (approx):** 1861
- **Columns:** 21
- **Date range (sample):** 2026-04-15 19:25:40.876844 → 2026-04-21 10:57:05.556065
- **PK:** ['visit_id', 'shelf_level', 'product_name']

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| visit_id | bigint | id/code (guess — verify) | (guess — verify) | - | 3; 3; 3; 3; 3 |
| shelf_level | nvarchar | attribute (guess — verify) | (guess — verify) | - | bottom_shelf; bottom_shelf; bottom_shelf; bottom_shelf; bott |
| sku_id | nvarchar | id/code (guess — verify) | (guess — verify) | - |  |
| product_name | nvarchar | dimension (guess — verify) | (guess — verify) | - | Boost; Cadbury Crunchie; Cadbury Dairy Milk (purple bar); Ca |
| facings | int | numeric (guess — verify) | (guess — verify) | - | 1; 3; 2; 2; 2 |
| shelf_share_percent | float | numeric (guess — verify) | (guess — verify) | - | 5.0; 25.0; 20.0; 15.0; 15.0 |
| quantity_visible | int | measure/quantity (guess — verify) | (guess — verify) | - | 4; 9; 4; 4; 6 |
| depth_estimate | int | numeric (guess — verify) | (guess — verify) | - | 4.0; 3.0; 2.0; 2.0; 3.0 |
| price | nvarchar | measure/amount (guess — verify) | (guess — verify) | - | $2.25; $1.75; $1.45; $1.09; $1.75 |
| promo_present | bit | numeric (guess — verify) | (guess — verify) | - | False; False; False; False; False |
| promo_compliant | bit | numeric (guess — verify) | (guess — verify) | - | True; True; True; True; True |
| x_position | float | numeric (guess — verify) | (guess — verify) | - | 0.94; 0.62; 0.34; 0.12; 0.8 |
| adjacent_skus | nvarchar | attribute (guess — verify) | (guess — verify) | - | ["Double Decker"]; ["Cadbury Dairy Milk (purple bar)", "Cadb |
| stock_status | nvarchar | dimension (guess — verify) | (guess — verify) | - | fully_stocked; fully_stocked; fully_stocked; fully_stocked;  |
| misaligned | bit | numeric (guess — verify) | (guess — verify) | - | False; False; False; False; False |
| confidence | float | numeric (guess — verify) | (guess — verify) | - | 0.76; 0.8; 0.76; 0.74; 0.78 |
| restocked | bit | numeric (guess — verify) | (guess — verify) | - | False; False; False; False; False |
| new_sku | bit | numeric (guess — verify) | (guess — verify) | - | True; True; True; True; True |
| removed_sku | bit | numeric (guess — verify) | (guess — verify) | - | False; False; False; False; False |
| sell_through_proxy | int | numeric (guess — verify) | (guess — verify) | - | 7.0; 0.0; 0.0; 0.0 |
| updated_at | datetime2 | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |

Example questions:
- How many rows are in mars.shelf_sku_daily?
- What is the date range of mars.shelf_sku_daily?
- Show top values for a categorical column in mars.shelf_sku_daily
- Sum of a numeric measure in mars.shelf_sku_daily (if any)
- List distinct dimension values from mars.shelf_sku_daily

### `dbo.voice_agent_data`

- **Purpose:** Business entity related to 'voice_agent_data' (1800 rows) (guess — verify)
- **One row:** One row ≈ one voice_agent_data record (guess — verify)
- **Rows (approx):** 1800
- **Columns:** 55
- **Date range (sample):** 2026-09-10 00:00:00 → 2026-09-20 00:00:00
- **PK:** (none detected)

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| flight_number | nvarchar | attribute (guess — verify) | (guess — verify) | - | AI0100; SG0101; 6E0102; UK0103; 6E0104 |
| airline | nvarchar | attribute (guess — verify) | (guess — verify) | - | Air India; SpiceJet; IndiGo; Vistara; IndiGo |
| origin | nvarchar | attribute (guess — verify) | (guess — verify) | - | DEL; DEL; DEL; DEL; DEL |
| destination | nvarchar | attribute (guess — verify) | (guess — verify) | - | BOM; BLR; HYD; MAA; CCU |
| flight_date | date | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| departure_time | nvarchar | date (guess — verify) | (guess — verify) | - | 07:00; 17:00; 16:00; 22:00; 21:00 |
| arrival_time | nvarchar | date (guess — verify) | (guess — verify) | - | 09:10; 19:50; 18:20; 00:55; 23:25 |
| flight_status | nvarchar | dimension (guess — verify) | (guess — verify) | - | Delayed; Delayed; Delayed; Cancelled; On Time |
| booking_status | nvarchar | dimension (guess — verify) | (guess — verify) | - | Sold Out; Sold Out; Limited Availability; Limited Availabili |
| available_seats | bigint | numeric (guess — verify) | (guess — verify) | - | 0; 0; 5; 4; 4 |
| stops | bigint | numeric (guess — verify) | (guess — verify) | - | 0; 0; 0; 0; 0 |
| layover_1_airport | nvarchar | attribute (guess — verify) | (guess — verify) | - | BOM; HYD; DOH; KUL; FRA |
| layover_1_city | nvarchar | attribute (guess — verify) | (guess — verify) | - | Mumbai; Hyderabad; Doha; Kuala Lumpur; Frankfurt |
| layover_1_arrival_time | nvarchar | date (guess — verify) | (guess — verify) | - | 20:45; 14:24; 16:45; 13:45; 14:57 |
| layover_1_departure_time | nvarchar | date (guess — verify) | (guess — verify) | - | 02:45; 15:39; 17:45; 16:15; 16:42 |
| layover_1_duration_minutes | float | numeric (guess — verify) | (guess — verify) | - | 360.0; 75.0; 60.0; 150.0; 105.0 |
| layover_2_airport | nvarchar | attribute (guess — verify) | (guess — verify) | - | FRA; AUH; IST; CCU; SIN |
| layover_2_city | nvarchar | attribute (guess — verify) | (guess — verify) | - | Frankfurt; Abu Dhabi; Istanbul; Kolkata; Singapore |
| layover_2_arrival_time | nvarchar | date (guess — verify) | (guess — verify) | - | 02:45; 10:30; 23:27; 06:46; 04:57 |
| layover_2_departure_time | nvarchar | date (guess — verify) | (guess — verify) | - | 04:30; 16:30; 05:27; 09:46; 06:27 |
| layover_2_duration_minutes | float | numeric (guess — verify) | (guess — verify) | - | 105.0; 360.0; 360.0; 180.0; 90.0 |
| total_journey_duration_minutes | bigint | measure/amount (guess — verify) | (guess — verify) | - | 130; 170; 140; 175; 145 |
| final_arrival_date | date | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| connection_type | nvarchar | dimension (guess — verify) | (guess — verify) | - | Non-stop; Non-stop; Non-stop; Non-stop; Non-stop |
| airport_change_required | nvarchar | attribute (guess — verify) | (guess — verify) | - | No; No; No; No; No |
| self_transfer | nvarchar | attribute (guess — verify) | (guess — verify) | - | No; No; No; No; No |
| separate_tickets | nvarchar | attribute (guess — verify) | (guess — verify) | - | No; No; No; No; No |
| overnight_layover | nvarchar | attribute (guess — verify) | (guess — verify) | - | No; No; No; No; No |
| minimum_connection_time_minutes | float | date (guess — verify) | (guess — verify) | - | 60.0; 60.0; 60.0; 60.0; 60.0 |
| aircraft_type | nvarchar | dimension (guess — verify) | (guess — verify) | - | Airbus A320neo; Boeing 737-800; Airbus A320neo; Airbus A321; |
| cabin_class | nvarchar | attribute (guess — verify) | (guess — verify) | - | Economy; Economy; Economy; Economy; Economy |
| fare_type | nvarchar | dimension (guess — verify) | (guess — verify) | - | Flex; Saver; Flex; Flex; Flex |
| distance_km | bigint | numeric (guess — verify) | (guess — verify) | - | 1148; 1740; 1250; 1760; 1305 |
| departure_terminal | nvarchar | attribute (guess — verify) | (guess — verify) | - | T3; T1; T1; T1; T1 |
| departure_gate | nvarchar | attribute (guess — verify) | (guess — verify) | - | C19; B29; A15; A6; A11 |
| baggage_allowance_kg | bigint | numeric (guess — verify) | (guess — verify) | - | 15; 20; 15; 15; 20 |
| cabin_baggage_kg | bigint | numeric (guess — verify) | (guess — verify) | - | 7; 7; 7; 7; 7 |
| meal_included | nvarchar | attribute (guess — verify) | (guess — verify) | - | Yes; No; No; No; Yes |
| seat_selection | nvarchar | attribute (guess — verify) | (guess — verify) | - | Included; Paid; Included; Included; Included |
| refundable | nvarchar | attribute (guess — verify) | (guess — verify) | - | Yes; No; Yes; Yes; Yes |
| changeable | nvarchar | attribute (guess — verify) | (guess — verify) | - | Yes; No; Yes; Yes; Yes |
| change_fee_inr | bigint | numeric (guess — verify) | (guess — verify) | - | 0; 3000; 0; 0; 0 |
| cancellation_fee_inr | bigint | numeric (guess — verify) | (guess — verify) | - | 0; 4500; 0; 0; 0 |
| base_fare_inr | bigint | numeric (guess — verify) | (guess — verify) | - | 850; 1150; 1150; 1050; 1500 |
| taxes_fees_inr | bigint | numeric (guess — verify) | (guess — verify) | - | 100; 200; 200; 200; 250 |
| total_fare_inr | bigint | measure/amount (guess — verify) | (guess — verify) | - | 950; 1350; 1350; 1250; 1750 |
| currency | nvarchar | attribute (guess — verify) | (guess — verify) | - | INR; INR; INR; INR; INR |
| booking_class | nvarchar | attribute (guess — verify) | (guess — verify) | - | Economy Flex; Economy Saver; Economy Flex; Economy Flex; Eco |
| onboard_wifi | nvarchar | attribute (guess — verify) | (guess — verify) | - | Yes; No; No; No; No |
| entertainment | nvarchar | attribute (guess — verify) | (guess — verify) | - | No; No; No; No; No |
| power_outlet | nvarchar | attribute (guess — verify) | (guess — verify) | - | No; Yes; Yes; No; Yes |
| usb_charging | nvarchar | attribute (guess — verify) | (guess — verify) | - | No; Yes; Yes; Yes; No |
| seat_pitch_inches | bigint | numeric (guess — verify) | (guess — verify) | - | 30; 30; 30; 30; 30 |
| check_in_opens_hours_before | bigint | numeric (guess — verify) | (guess — verify) | - | 48; 48; 48; 48; 48 |
| check_in_closes_minutes_before | bigint | numeric (guess — verify) | (guess — verify) | - | 60; 60; 60; 60; 60 |

Example questions:
- How many rows are in dbo.voice_agent_data?
- What is the date range of dbo.voice_agent_data?
- Show top values for a categorical column in dbo.voice_agent_data
- Sum of a numeric measure in dbo.voice_agent_data (if any)
- List distinct dimension values from dbo.voice_agent_data

### `retail.Payments`

- **Purpose:** Business entity related to 'Payments' (1000 rows) (guess — verify)
- **One row:** One row ≈ one Payment record (guess — verify)
- **Rows (approx):** 1000
- **Columns:** 4
- **PK:** (none detected)

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| payment_id | varchar | id/code (guess — verify) | (guess — verify) | - | P-201; P-202; P-203; P-204; P-205 |
| payment_method | varchar | attribute (guess — verify) | (guess — verify) | - | Online Banking; Mobile Payment; Debit Card; Mobile Payment;  |
| payment_status | varchar | dimension (guess — verify) | (guess — verify) | - | Pending; Failed; Failed; Pending; Pending |
| transaction_date | varchar | date (guess — verify) | (guess — verify) | dates_stored_as_text | ****; ****; ****; ****; **** |

Example questions:
- How many rows are in retail.Payments?
- What is the date range of retail.Payments?
- Show top values for a categorical column in retail.Payments
- Sum of a numeric measure in retail.Payments (if any)
- List distinct dimension values from retail.Payments

### `retail.Products`

- **Purpose:** Business entity related to 'Products' (1000 rows) (guess — verify)
- **One row:** One row ≈ one Product record (guess — verify)
- **Rows (approx):** 1000
- **Columns:** 9
- **PK:** (none detected)

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| category_id | bigint | id/code (guess — verify) | (guess — verify) | - | 102; 103; 107; 103; 106 |
| product_type | varchar | dimension (guess — verify) | (guess — verify) | - | Smartwatch; Running Shoes; Game Disc; Tennis Racket; Doll |
| product_brand | varchar | attribute (guess — verify) | (guess — verify) | - | Fitbit; Adidas; Nintendo; Wilson; Barbie |
| product_name | varchar | dimension (guess — verify) | (guess — verify) | - | Fitbit Versa 3; Adidas Ultraboost Shoes; The Legend of Zelda |
| sales | bigint | measure/amount (guess — verify) | (guess — verify) | - | 5902; 1561; 2162; 7815; 5388 |
| rating | float | numeric (guess — verify) | (guess — verify) | - | 2.6; 4.4; 4.7; 3.3; 2.1 |
| price | bigint | measure/amount (guess — verify) | (guess — verify) | - | 396048; 91209; 389896; 154009; 68112 |
| warranty_period | bigint | numeric (guess — verify) | (guess — verify) | - | 24; 6; 24; 24; 24 |
| stock_quantity | bigint | measure/quantity (guess — verify) | (guess — verify) | - | 291; 394; 26; 329; 19 |

Example questions:
- How many rows are in retail.Products?
- What is the date range of retail.Products?
- Show top values for a categorical column in retail.Products
- Sum of a numeric measure in retail.Products (if any)
- List distinct dimension values from retail.Products

### `retail.Purchase History`

- **Purpose:** Business entity related to 'Purchase History' (1000 rows) (guess — verify)
- **One row:** One row ≈ one Purchase History record (guess — verify)
- **Rows (approx):** 1000
- **Columns:** 3
- **PK:** (none detected)

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| purchase_date | varchar | date (guess — verify) | (guess — verify) | dates_stored_as_text | ****; ****; ****; ****; **** |
| product_pricing | bigint | numeric (guess — verify) | (guess — verify) | - | 295703; 499258; 273484; 382300; 488563 |
| payment_id | varchar | id/code (guess — verify) | (guess — verify) | - | P-201; P-202; P-203; P-204; P-205 |

Example questions:
- How many rows are in retail.Purchase History?
- What is the date range of retail.Purchase History?
- Show top values for a categorical column in retail.Purchase History
- Sum of a numeric measure in retail.Purchase History (if any)
- List distinct dimension values from retail.Purchase History

### `retail.User Details`

- **Purpose:** Business entity related to 'User Details' (1000 rows) (guess — verify)
- **One row:** One row ≈ one User Detail record (guess — verify)
- **Rows (approx):** 1000
- **Columns:** 3
- **PK:** (none detected)

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| user_detail | varchar | attribute (guess — verify) | (guess — verify) | - | Regular customer; Premium customer; New customer; Returning  |
| email | varchar | attribute (guess — verify) | (guess — verify) | ;PII:email | ****; ****; ****; ****; **** |
| phone | varchar | attribute (guess — verify) | (guess — verify) | ;PII:phone | ****; ****; ****; ****; **** |

Example questions:
- How many rows are in retail.User Details?
- What is the date range of retail.User Details?
- Show top values for a categorical column in retail.User Details
- Sum of a numeric measure in retail.User Details (if any)
- List distinct dimension values from retail.User Details

### `dbo.AON_mf_sql_data`

- **Purpose:** Business entity related to 'AON_mf_sql_data' (821 rows) (guess — verify)
- **One row:** One row ≈ one AON_mf_sql_data record (guess — verify)
- **Rows (approx):** 821
- **Columns:** 37
- **Date range (sample):** 1995-02-10 00:00:00 → 2024-12-27 00:00:00
- **PK:** (none detected)

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| funds | nvarchar | attribute (guess — verify) | (guess — verify) | - | Aditya Birla SL Active Debt Multi-Mgr FoF(G); Aditya Birla S |
| fund_manager | nvarchar | attribute (guess — verify) | (guess — verify) | - | Kaustubh Gupta; Lovelish Solanki; Vinod Narayan Bhat; Chanch |
| category | nvarchar | dimension (guess — verify) | (guess — verify) | - | FOF-DOM; HY-ARB; FOF-DOM; HY-SOL; HY-DYN |
| rupeevestrating | nvarchar | attribute (guess — verify) | (guess — verify) | - | Unrated; 3; Unrated; 2; 4 |
| aum_in_rs_cr | nvarchar | attribute (guess — verify) | (guess — verify) | numbers_stored_as_text | ****; ****; ****; 1087.2; **** |
| expenseratio_pct | nvarchar | attribute (guess — verify) | (guess — verify) | numbers_stored_as_text | ****; 1.01; 1.25; ****; 1.8 |
| fund_type | nvarchar | dimension (guess — verify) | (guess — verify) | - | Open Ended; Open Ended; Open Ended; Open Ended; Open Ended |
| inception_date | date | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| benchmark_index | nvarchar | attribute (guess — verify) | (guess — verify) | - | CRISIL Composite Bond Index; Nifty 50 Arbitrage - TRI; CRISI |
| nav | nvarchar | attribute (guess — verify) | (guess — verify) | numbers_stored_as_text | ****; ****; ****; 19.68; 100.81 |
| c_52_weekhigh_nav | nvarchar | attribute (guess — verify) | (guess — verify) | numbers_stored_as_text | ****; ****; ****; ****; 104.73 |
| c_52_weeklow_nav | nvarchar | attribute (guess — verify) | (guess — verify) | numbers_stored_as_text | ****; ****; ****; ****; **** |
| return_pct_1_mo | nvarchar | attribute (guess — verify) | (guess — verify) | numbers_stored_as_text | ****; ****; ****; ****; **** |
| return_pct_3_mo | nvarchar | attribute (guess — verify) | (guess — verify) | numbers_stored_as_text | ****; ****; ****; ****; **** |
| return_pct_6_mo | nvarchar | attribute (guess — verify) | (guess — verify) | numbers_stored_as_text | ****; ****; ****; ****; **** |
| return_pct_1_yr | nvarchar | attribute (guess — verify) | (guess — verify) | numbers_stored_as_text | ****; ****; 16.57; ****; 13.1 |
| return_pct_2_yrs | nvarchar | attribute (guess — verify) | (guess — verify) | numbers_stored_as_text | ****; ****; ****; ****; 15.08 |
| return_pct_3_yrs | nvarchar | attribute (guess — verify) | (guess — verify) | - | ****; ****; ****; 12.6; 11.42 |
| return_pct_5_yrs | nvarchar | attribute (guess — verify) | (guess — verify) | - | 6.21; ****; 16.02; 12.69; 12.44 |
| return_pct_10_yrs | nvarchar | attribute (guess — verify) | (guess — verify) | - | ****; ****; 11.93; -; 10.5 |
| turnover_ratio_pct | nvarchar | attribute (guess — verify) | (guess — verify) | - | -; 1402; -; 58; 278 |
| no_ofstocks | nvarchar | attribute (guess — verify) | (guess — verify) | - | -; 191; -; 63; 98 |
| avg_market_cap_in_rs_cr | nvarchar | attribute (guess — verify) | (guess — verify) | - | -; 205260; -; 121321; 211944 |
| large_cap_pct | nvarchar | attribute (guess — verify) | (guess — verify) | - | -; ****; -; ****; **** |
| mid_cap_pct | nvarchar | attribute (guess — verify) | (guess — verify) | - | -; 15.08; -; 11.69; **** |
| small_cap_pct | nvarchar | attribute (guess — verify) | (guess — verify) | - | -; ****; -; ****; **** |
| highest_sector | nvarchar | attribute (guess — verify) | (guess — verify) | - | -; Financials; -; Financials; Financials |
| avg_maturity_in_yrs | nvarchar | attribute (guess — verify) | (guess — verify) | - | -; 1.02; -; -; 3.73 |
| mod_duration_in_yrs | nvarchar | attribute (guess — verify) | (guess — verify) | - | -; ****; -; -; **** |
| yield_to_maturity_pct | nvarchar | attribute (guess — verify) | (guess — verify) | - | -; 7.5; -; -; **** |
| alpha | nvarchar | attribute (guess — verify) | (guess — verify) | numbers_stored_as_text | ****; ****; ****; ****; **** |
| sharpe | nvarchar | attribute (guess — verify) | (guess — verify) | numbers_stored_as_text | ****; ****; ****; ****; **** |
| sortino | nvarchar | attribute (guess — verify) | (guess — verify) | numbers_stored_as_text | ****; ****; 1.54; 1.01; **** |
| beta | nvarchar | attribute (guess — verify) | (guess — verify) | numbers_stored_as_text | ****; ****; ****; 2.23; 1.23 |
| standard_deviation | nvarchar | attribute (guess — verify) | (guess — verify) | numbers_stored_as_text | 1.74; ****; 11.67; 15.85; **** |
| classification | nvarchar | attribute (guess — verify) | (guess — verify) | - | FoFs : Domestic; Hybrid : Arbitrage; FoFs : Domestic; Hybrid |
| exit_load_remarks | nvarchar | attribute (guess — verify) | (guess — verify) | - | 0.25% on or before 15D Nil after 15D; 0.25% on or before 15D |

Example questions:
- How many rows are in dbo.AON_mf_sql_data?
- What is the date range of dbo.AON_mf_sql_data?
- Show top values for a categorical column in dbo.AON_mf_sql_data
- Sum of a numeric measure in dbo.AON_mf_sql_data (if any)
- List distinct dimension values from dbo.AON_mf_sql_data

### `ase.project_skill_demand`

- **Purpose:** Business entity related to 'project_skill_demand' (661 rows) (guess — verify)
- **One row:** One row ≈ one project_skill_demand record (guess — verify)
- **Rows (approx):** 661
- **Columns:** 6
- **PK:** ['project_skill_demand_id']

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| project_skill_demand_id | varchar | id/code (guess — verify) | (guess — verify) | - | PSD0001; PSD0002; PSD0003; PSD0004; PSD0005 |
| project_id | varchar | id/code (guess — verify) | (guess — verify) | - | P001; P001; P001; P001; P002 |
| skill_name | varchar | dimension (guess — verify) | (guess — verify) | - | ML Engineering; LLM & Agents; MLOps; Process Automation; SQL |
| required_fte | float | numeric (guess — verify) | (guess — verify) | - | 0.61; 0.37; 0.37; 0.25; 0.66 |
| importance | varchar | attribute (guess — verify) | (guess — verify) | - | CRITICAL; IMPORTANT; IMPORTANT; SUPPORTING; CRITICAL |
| data_status | varchar | dimension (guess — verify) | (guess — verify) | - | SYNTHETIC_DEMO; SYNTHETIC_DEMO; SYNTHETIC_DEMO; SYNTHETIC_DE |

Example questions:
- How many rows are in ase.project_skill_demand?
- What is the date range of ase.project_skill_demand?
- Show top values for a categorical column in ase.project_skill_demand
- Sum of a numeric measure in ase.project_skill_demand (if any)
- List distinct dimension values from ase.project_skill_demand

### `dbo.GCC_Hackathon_project_skill_demand`

- **Purpose:** Business entity related to 'GCC_Hackathon_project_skill_demand' (661 rows) (guess — verify)
- **One row:** One row ≈ one GCC_Hackathon_project_skill_demand record (guess — verify)
- **Rows (approx):** 661
- **Columns:** 6
- **PK:** (none detected)

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| project_skill_demand_id | nvarchar | id/code (guess — verify) | (guess — verify) | - | PSD0001; PSD0002; PSD0003; PSD0004; PSD0005 |
| project_id | nvarchar | id/code (guess — verify) | (guess — verify) | - | P001; P001; P001; P001; P002 |
| skill_name | nvarchar | dimension (guess — verify) | (guess — verify) | - | ML Engineering; LLM & Agents; MLOps; Process Automation; SQL |
| required_fte | float | numeric (guess — verify) | (guess — verify) | - | 0.61; 0.37; 0.37; 0.25; 0.66 |
| importance | nvarchar | attribute (guess — verify) | (guess — verify) | - | CRITICAL; IMPORTANT; IMPORTANT; SUPPORTING; CRITICAL |
| data_status | nvarchar | dimension (guess — verify) | (guess — verify) | - | SYNTHETIC_DEMO; SYNTHETIC_DEMO; SYNTHETIC_DEMO; SYNTHETIC_DE |

Example questions:
- How many rows are in dbo.GCC_Hackathon_project_skill_demand?
- What is the date range of dbo.GCC_Hackathon_project_skill_demand?
- Show top values for a categorical column in dbo.GCC_Hackathon_project_skill_demand
- Sum of a numeric measure in dbo.GCC_Hackathon_project_skill_demand (if any)
- List distinct dimension values from dbo.GCC_Hackathon_project_skill_demand

### `dbo.GCC hackathon employee project allocations`

- **Purpose:** Business entity related to 'GCC hackathon employee project allocations' (562 rows) (guess — verify)
- **One row:** One row ≈ one GCC hackathon employee project allocation record (guess — verify)
- **Rows (approx):** 562
- **Columns:** 5
- **PK:** (none detected)

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| employee_id | nvarchar | id/code (guess — verify) | (guess — verify) | - | E018; E056; E048; E034; E088 |
| project_id | nvarchar | id/code (guess — verify) | (guess — verify) | - | P056; P056; P056; P085; P085 |
| department | nvarchar | attribute (guess — verify) | (guess — verify) | - | AI Engineering; AI Engineering; AI Engineering; AI Engineeri |
| allocation_month | nvarchar | attribute (guess — verify) | (guess — verify) | - | 2025-01; 2025-01; 2025-01; 2025-01; 2025-01 |
| allocation_pct | bigint | numeric (guess — verify) | (guess — verify) | - | 30; 30; 30; 50; 50 |

Example questions:
- How many rows are in dbo.GCC hackathon employee project allocations?
- What is the date range of dbo.GCC hackathon employee project allocations?
- Show top values for a categorical column in dbo.GCC hackathon employee project allocations
- Sum of a numeric measure in dbo.GCC hackathon employee project allocations (if any)
- List distinct dimension values from dbo.GCC hackathon employee project allocations

### `ase.client_revenue_monthly`

- **Purpose:** Business entity related to 'client_revenue_monthly' (519 rows) (guess — verify)
- **One row:** One row ≈ one client_revenue_monthly record (guess — verify)
- **Rows (approx):** 519
- **Columns:** 8
- **PK:** ['revenue_record_id']

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| revenue_record_id | varchar | measure/amount (guess — verify) | (guess — verify) | - | RR0001; RR0002; RR0003; RR0004; RR0005 |
| client_id | varchar | id/code (guess — verify) | (guess — verify) | - | CL01; CL02; CL02; CL05; CL01 |
| contract_id | varchar | id/code (guess — verify) | (guess — verify) | - | CT001; CT006; CT008; CT017; CT005 |
| department_name | varchar | dimension (guess — verify) | (guess — verify) | - | AI Engineering; AI Engineering; AI Engineering; AI Engineeri |
| month | varchar | attribute (guess — verify) | (guess — verify) | - | 2025-01; 2025-01; 2025-01; 2025-01; 2025-01 |
| recognized_revenue_inr | bigint | measure/amount (guess — verify) | (guess — verify) | - | 10873636; 5284016; 4376264; 5596534; 16695685 |
| planned_revenue_inr | bigint | measure/amount (guess — verify) | (guess — verify) | - | 9678958; 5899583; 3409583; 4046250; 9633333 |
| data_status | varchar | dimension (guess — verify) | (guess — verify) | - | SYNTHETIC_DEMO; SYNTHETIC_DEMO; SYNTHETIC_DEMO; SYNTHETIC_DE |

Example questions:
- How many rows are in ase.client_revenue_monthly?
- What is the date range of ase.client_revenue_monthly?
- Show top values for a categorical column in ase.client_revenue_monthly
- Sum of a numeric measure in ase.client_revenue_monthly (if any)
- List distinct dimension values from ase.client_revenue_monthly

### `dbo.GCC_Hackathon_client_revenue_monthly (1)`

- **Purpose:** Business entity related to 'GCC_Hackathon_client_revenue_monthly (1)' (519 rows) (guess — verify)
- **One row:** One row ≈ one GCC_Hackathon_client_revenue_monthly (1) record (guess — verify)
- **Rows (approx):** 519
- **Columns:** 8
- **PK:** (none detected)

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| revenue_record_id | nvarchar | measure/amount (guess — verify) | (guess — verify) | - | RR0001; RR0002; RR0003; RR0004; RR0005 |
| client_id | nvarchar | id/code (guess — verify) | (guess — verify) | - | CL01; CL02; CL02; CL05; CL01 |
| contract_id | nvarchar | id/code (guess — verify) | (guess — verify) | - | CT001; CT006; CT008; CT017; CT005 |
| department_name | nvarchar | dimension (guess — verify) | (guess — verify) | - | AI Engineering; AI Engineering; AI Engineering; AI Engineeri |
| month | nvarchar | attribute (guess — verify) | (guess — verify) | - | 2025-01; 2025-01; 2025-01; 2025-01; 2025-01 |
| recognized_revenue_inr | bigint | measure/amount (guess — verify) | (guess — verify) | - | 10873636; 5284016; 4376264; 5596534; 16695685 |
| planned_revenue_inr | bigint | measure/amount (guess — verify) | (guess — verify) | - | 9678958; 5899583; 3409583; 4046250; 9633333 |
| data_status | nvarchar | dimension (guess — verify) | (guess — verify) | - | SYNTHETIC_DEMO; SYNTHETIC_DEMO; SYNTHETIC_DEMO; SYNTHETIC_DE |

Example questions:
- How many rows are in dbo.GCC_Hackathon_client_revenue_monthly (1)?
- What is the date range of dbo.GCC_Hackathon_client_revenue_monthly (1)?
- Show top values for a categorical column in dbo.GCC_Hackathon_client_revenue_monthly (1)
- Sum of a numeric measure in dbo.GCC_Hackathon_client_revenue_monthly (1) (if any)
- List distinct dimension values from dbo.GCC_Hackathon_client_revenue_monthly (1)

### `dbo.stocks`

- **Purpose:** Business entity related to 'stocks' (500 rows) (guess — verify)
- **One row:** One row ≈ one stock record (guess — verify)
- **Rows (approx):** 500
- **Columns:** 9
- **Date range (sample):** 2024-01-02 00:00:00 → 2024-03-09 00:00:00
- **PK:** ['id']

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| id | int | id/code (guess — verify) | (guess — verify) | - | 1; 2; 3; 4; 5 |
| ticker | varchar | attribute (guess — verify) | (guess — verify) | - | AAPL; AAPL; AAPL; AAPL; AAPL |
| trade_date | date | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| open_price | decimal | measure/amount (guess — verify) | (guess — verify) | - | 170.0000; 169.6251; 171.0246; 172.1080; 173.5452 |
| high_price | decimal | measure/amount (guess — verify) | (guess — verify) | - | 171.2880; 171.8216; 175.1602; 176.8770; 177.2072 |
| low_price | decimal | measure/amount (guess — verify) | (guess — verify) | - | 167.2042; 167.8066; 170.7412; 171.4827; 171.9811 |
| close_price | decimal | measure/amount (guess — verify) | (guess — verify) | - | 169.6251; 171.0246; 172.1080; 173.5452; 175.9626 |
| volume | bigint | numeric (guess — verify) | (guess — verify) | - | 73950316; 77292717; 21721021; 41287973; 69152091 |
| adj_close | decimal | numeric (guess — verify) | (guess — verify) | - | 169.6246; 170.9006; 172.0649; 173.5113; 175.8812 |

Example questions:
- How many rows are in dbo.stocks?
- What is the date range of dbo.stocks?
- Show top values for a categorical column in dbo.stocks
- Sum of a numeric measure in dbo.stocks (if any)
- List distinct dimension values from dbo.stocks

### `mars_simulator.retail_planogram_mock_data`

- **Purpose:** Business entity related to 'retail_planogram_mock_data' (499 rows) (guess — verify)
- **One row:** One row ≈ one retail_planogram_mock_data record (guess — verify)
- **Rows (approx):** 499
- **Columns:** 23
- **PK:** (none detected)

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| store_id | bigint | id/code (guess — verify) | (guess — verify) | - | 310; 866; 789; 101; 644 |
| store_name | nvarchar | dimension (guess — verify) | (guess — verify) | - | Value Center; QuickStop Foods; City Hyper; Fresh Basket; Sup |
| status | nvarchar | dimension (guess — verify) | (guess — verify) | - | Completed; Active; Active; Pending; Active |
| risk_level | nvarchar | attribute (guess — verify) | (guess — verify) | - | Medium; Medium; Medium; High; Medium |
| compliance_percentage | float | numeric (guess — verify) | (guess — verify) | - | 80.0; 72.0; 75.0; 55.0; 78.0 |
| planogram_score | bigint | numeric (guess — verify) | (guess — verify) | - | 75; 68; 70; 50; 74 |
| oos_count | bigint | measure/quantity (guess — verify) | (guess — verify) | - | 3; 5; 5; 10; 4 |
| region | nvarchar | dimension (guess — verify) | (guess — verify) | - | North America; Asia Pacific; Asia Pacific; Asia Pacific; Asi |
| country | nvarchar | measure/quantity (guess — verify) | (guess — verify) | - | United States; India; India; India; India |
| city | nvarchar | attribute (guess — verify) | (guess — verify) | - | New York; Mumbai; Mumbai; Mumbai; Delhi |
| sku_id | bigint | id/code (guess — verify) | (guess — verify) | - | 1000; 1001; 1002; 1003; 1004 |
| product_name | nvarchar | dimension (guess — verify) | (guess — verify) | - | M&M Peanut; Extra Gum; Galaxy Smooth; Twix Pack; Snickers Ba |
| brand | nvarchar | attribute (guess — verify) | (guess — verify) | - | M&M's; Extra; Galaxy; Twix; Snickers |
| category | nvarchar | dimension (guess — verify) | (guess — verify) | - | Chocolate; Gum; Chocolate; Chocolate; Chocolate |
| shelf_units | bigint | measure/quantity (guess — verify) | (guess — verify) | - | 8; 0; 46; 39; 34 |
| backroom_units | bigint | measure/quantity (guess — verify) | (guess — verify) | - | 34; 23; 41; 69; 44 |
| units_sold | bigint | measure/quantity (guess — verify) | (guess — verify) | - | 33; 16; 4; 4; 16 |
| shelf_capacity | bigint | numeric (guess — verify) | (guess — verify) | - | 50; 50; 50; 50; 50 |
| expiry_days_remaining | bigint | numeric (guess — verify) | (guess — verify) | - | 8; 15; 84; 53; 73 |
| replenishment_status | nvarchar | dimension (guess — verify) | (guess — verify) | - | In Transit; In Transit; In Transit; In Transit; In Transit |
| date | bigint | date (guess — verify) | (guess — verify) | - | 46127; 46123; 46129; 46128; 46127 |
| incoming_stock_unit | bigint | numeric (guess — verify) | (guess — verify) | - | 14; 7; 20; 31; 54 |
| baseline_velocity | bigint | numeric (guess — verify) | (guess — verify) | - | 28; 17; 3; 3; 14 |

Example questions:
- How many rows are in mars_simulator.retail_planogram_mock_data?
- What is the date range of mars_simulator.retail_planogram_mock_data?
- Show top values for a categorical column in mars_simulator.retail_planogram_mock_data
- Sum of a numeric measure in mars_simulator.retail_planogram_mock_data (if any)
- List distinct dimension values from mars_simulator.retail_planogram_mock_data

### `dbo.GCC_Hackathon_ai_workload_monthly`

- **Purpose:** Business entity related to 'GCC_Hackathon_ai_workload_monthly' (480 rows) (guess — verify)
- **One row:** One row ≈ one GCC_Hackathon_ai_workload_monthly record (guess — verify)
- **Rows (approx):** 480
- **Columns:** 16
- **PK:** (none detected)

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| ai_workload_id | nvarchar | id/code (guess — verify) | (guess — verify) | - | AW0001; AW0002; AW0003; AW0004; AW0005 |
| month | nvarchar | attribute (guess — verify) | (guess — verify) | - | 2025-01; 2025-01; 2025-01; 2025-01; 2025-01 |
| department_name | nvarchar | dimension (guess — verify) | (guess — verify) | - | AI Engineering; AI Engineering; AI Engineering; AI Engineeri |
| model_name | nvarchar | dimension (guess — verify) | (guess — verify) | - | Nimbus Lite; Aurora Pro; Open-Weights 70B (in-house); Lattic |
| vendor_name | nvarchar | dimension (guess — verify) | (guess — verify) | - | Nimbus Compute; Aurora AI; In-house (open weights); Lattice  |
| model_tier | nvarchar | attribute (guess — verify) | (guess — verify) | - | LOW_COST; PREMIUM; SELF_HOSTED; STANDARD; LOW_COST |
| deployment_type | nvarchar | dimension (guess — verify) | (guess — verify) | - | VENDOR_API; VENDOR_API; SELF_HOSTED; VENDOR_API; VENDOR_API |
| monthly_requests | bigint | numeric (guess — verify) | (guess — verify) | - | 218402; 403310; 457083; 474434; 107540 |
| gpu_hours | float | numeric (guess — verify) | (guess — verify) | - | 0.0; 0.0; 1482.6; 0.0; 0.0 |
| ai_cost_inr | bigint | measure/amount (guess — verify) | (guess — verify) | - | 55072; 800367; 385476; 437924; 26784 |
| cost_per_1k_requests_inr | float | measure/amount (guess — verify) | (guess — verify) | - | 252.16; 1984.5; 843.34; 923.05; 249.06 |
| accuracy_score_pct | float | numeric (guess — verify) | (guess — verify) | - | 81.9; 94.8; 87.7; 90.3; 79.5 |
| incorrect_recommendation_rate_pct | float | numeric (guess — verify) | (guess — verify) | - | 7.1; 1.7; 6.0; 3.8; 8.0 |
| human_override_rate_pct | float | numeric (guess — verify) | (guess — verify) | - | 12.0; 5.4; 9.8; 6.9; 12.2 |
| agent_task_share_pct | float | numeric (guess — verify) | (guess — verify) | - | 18.7; 8.7; 12.5; 13.6; 28.1 |
| data_status | nvarchar | dimension (guess — verify) | (guess — verify) | - | SYNTHETIC_DEMO; SYNTHETIC_DEMO; SYNTHETIC_DEMO; SYNTHETIC_DE |

Example questions:
- How many rows are in dbo.GCC_Hackathon_ai_workload_monthly?
- What is the date range of dbo.GCC_Hackathon_ai_workload_monthly?
- Show top values for a categorical column in dbo.GCC_Hackathon_ai_workload_monthly
- Sum of a numeric measure in dbo.GCC_Hackathon_ai_workload_monthly (if any)
- List distinct dimension values from dbo.GCC_Hackathon_ai_workload_monthly

### `dbo.HRs6`

- **Purpose:** Business entity related to 'HRs6' (322 rows) (guess — verify)
- **One row:** One row ≈ one HRs6 record (guess — verify)
- **Rows (approx):** 322
- **Columns:** 6
- **PK:** ['ID']

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| ID | int | id/code (guess — verify) | (guess — verify) | - | 1; 2; 3; 4; 5 |
| PDF_Name | nvarchar | dimension (guess — verify) | (guess — verify) | - | Budget_2024-25_(1)_3.pdf; Budget_2024-25_(1)_3.pdf; Budget_2 |
| DocumentId | nvarchar | id/code (guess — verify) | (guess — verify) | - | chunk_0; chunk_1; chunk_2; chunk_3; chunk_4 |
| Content | nvarchar | attribute (guess — verify) | (guess — verify) | - | ****; CONTENTS 
 
PART – A 
 Page No. 
Introduction 1 
Globa |
| Embedding | nvarchar | attribute (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| VectorBinary | vector | attribute (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |

Example questions:
- How many rows are in dbo.HRs6?
- What is the date range of dbo.HRs6?
- Show top values for a categorical column in dbo.HRs6
- Sum of a numeric measure in dbo.HRs6 (if any)
- List distinct dimension values from dbo.HRs6

### `dbo.GCC_Hackathon_service_monthly`

- **Purpose:** Business entity related to 'GCC_Hackathon_service_monthly' (288 rows) (guess — verify)
- **One row:** One row ≈ one GCC_Hackathon_service_monthly record (guess — verify)
- **Rows (approx):** 288
- **Columns:** 20
- **PK:** (none detected)

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| service_record_id | nvarchar | id/code (guess — verify) | (guess — verify) | - | SM0001; SM0002; SM0003; SM0004; SM0005 |
| month | nvarchar | attribute (guess — verify) | (guess — verify) | - | 2025-01; 2025-01; 2025-01; 2025-01; 2025-01 |
| service_id | nvarchar | id/code (guess — verify) | (guess — verify) | - | SV01; SV02; SV03; SV04; SV05 |
| service_name | nvarchar | dimension (guess — verify) | (guess — verify) | - | Model Serving Platform; Prompt and Agent Orchestration; Ente |
| service_line_id | nvarchar | id/code (guess — verify) | (guess — verify) | - | SL01; SL01; SL02; SL03; SL03 |
| department_name | nvarchar | dimension (guess — verify) | (guess — verify) | - | AI Engineering; AI Engineering; AI Engineering; Data Enginee |
| criticality | nvarchar | attribute (guess — verify) | (guess — verify) | - | CRITICAL; HIGH; MEDIUM; CRITICAL; CRITICAL |
| revenue_share_of_service_line_pct | bigint | measure/amount (guess — verify) | (guess — verify) | - | 65; 35; 100; 55; 45 |
| attributed_revenue_inr | bigint | measure/amount (guess — verify) | (guess — verify) | - | 10502474; 5655178; 9972798; 12369390; 10120410 |
| revenue_per_hour_inr | bigint | measure/amount (guess — verify) | (guess — verify) | - | 14116; 7601; 13404; 16626; 13603 |
| sla_target_pct | float | numeric (guess — verify) | (guess — verify) | - | 99.01; 99.01; 98.0; 99.01; 99.01 |
| availability_pct | float | numeric (guess — verify) | (guess — verify) | - | 99.288; 99.435; 100.0; 100.0; 100.0 |
| incident_count | bigint | measure/quantity (guess — verify) | (guess — verify) | - | 2; 1; 0; 0; 0 |
| major_incident_count | bigint | measure/quantity (guess — verify) | (guess — verify) | - | 0; 0; 0; 0; 0 |
| security_incident_count | bigint | measure/quantity (guess — verify) | (guess — verify) | - | 0; 0; 0; 0; 0 |
| downtime_hours | float | date (guess — verify) | (guess — verify) | - | 5.3; 4.2; 0.0; 0.0; 0.0 |
| sla_breach_flag | bigint | numeric (guess — verify) | (guess — verify) | - | 0; 0; 0; 0; 0 |
| consecutive_breach_months | bigint | numeric (guess — verify) | (guess — verify) | - | 0; 0; 0; 0; 0 |
| sla_penalty_exposure_inr | bigint | numeric (guess — verify) | (guess — verify) | - | 0; 0; 0; 0; 0 |
| data_status | nvarchar | dimension (guess — verify) | (guess — verify) | - | SYNTHETIC_DEMO; SYNTHETIC_DEMO; SYNTHETIC_DEMO; SYNTHETIC_DE |

Example questions:
- How many rows are in dbo.GCC_Hackathon_service_monthly?
- What is the date range of dbo.GCC_Hackathon_service_monthly?
- Show top values for a categorical column in dbo.GCC_Hackathon_service_monthly
- Sum of a numeric measure in dbo.GCC_Hackathon_service_monthly (if any)
- List distinct dimension values from dbo.GCC_Hackathon_service_monthly

### `ase.contract_projects`

- **Purpose:** Business entity related to 'contract_projects' (264 rows) (guess — verify)
- **One row:** One row ≈ one contract_project record (guess — verify)
- **Rows (approx):** 264
- **Columns:** 5
- **PK:** ['contract_project_id']

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| contract_project_id | varchar | id/code (guess — verify) | (guess — verify) | - | CP001; CP002; CP003; CP004; CP005 |
| contract_id | varchar | id/code (guess — verify) | (guess — verify) | - | CT018; CT002; CT019; CT027; CT002 |
| project_id | varchar | id/code (guess — verify) | (guess — verify) | - | P001; P002; P003; P004; P005 |
| allocation_pct | bigint | numeric (guess — verify) | (guess — verify) | - | 100; 100; 100; 100; 100 |
| data_status | varchar | dimension (guess — verify) | (guess — verify) | - | SYNTHETIC_DEMO; SYNTHETIC_DEMO; SYNTHETIC_DEMO; SYNTHETIC_DE |

Example questions:
- How many rows are in ase.contract_projects?
- What is the date range of ase.contract_projects?
- Show top values for a categorical column in ase.contract_projects
- Sum of a numeric measure in ase.contract_projects (if any)
- List distinct dimension values from ase.contract_projects

### `dbo.GCC_Hackathon_contract_projects`

- **Purpose:** Business entity related to 'GCC_Hackathon_contract_projects' (264 rows) (guess — verify)
- **One row:** One row ≈ one GCC_Hackathon_contract_project record (guess — verify)
- **Rows (approx):** 264
- **Columns:** 5
- **PK:** (none detected)

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| contract_project_id | nvarchar | id/code (guess — verify) | (guess — verify) | - | CP001; CP002; CP003; CP004; CP005 |
| contract_id | nvarchar | id/code (guess — verify) | (guess — verify) | - | CT018; CT002; CT019; CT027; CT002 |
| project_id | nvarchar | id/code (guess — verify) | (guess — verify) | - | P001; P002; P003; P004; P005 |
| allocation_pct | bigint | numeric (guess — verify) | (guess — verify) | - | 100; 100; 100; 100; 100 |
| data_status | nvarchar | dimension (guess — verify) | (guess — verify) | - | SYNTHETIC_DEMO; SYNTHETIC_DEMO; SYNTHETIC_DEMO; SYNTHETIC_DE |

Example questions:
- How many rows are in dbo.GCC_Hackathon_contract_projects?
- What is the date range of dbo.GCC_Hackathon_contract_projects?
- Show top values for a categorical column in dbo.GCC_Hackathon_contract_projects
- Sum of a numeric measure in dbo.GCC_Hackathon_contract_projects (if any)
- List distinct dimension values from dbo.GCC_Hackathon_contract_projects

### `ase.customer_monthly`

- **Purpose:** Business entity related to 'customer_monthly' (259 rows) (guess — verify)
- **One row:** One row ≈ one customer_monthly record (guess — verify)
- **Rows (approx):** 259
- **Columns:** 9
- **PK:** ['customer_record_id']

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| customer_record_id | varchar | id/code (guess — verify) | (guess — verify) | - | CM0001; CM0002; CM0003; CM0004; CM0005 |
| client_id | varchar | id/code (guess — verify) | (guess — verify) | - | CL01; CL02; CL03; CL04; CL05 |
| month | varchar | attribute (guess — verify) | (guess — verify) | - | 2025-01; 2025-01; 2025-01; 2025-01; 2025-01 |
| customer_satisfaction_score | float | numeric (guess — verify) | (guess — verify) | - | 74.0; 75.7; 79.9; 60.5; 69.8 |
| service_level_percentage | float | numeric (guess — verify) | (guess — verify) | - | 98.66; 97.98; 98.36; 97.52; 97.9 |
| complaint_count | bigint | measure/quantity (guess — verify) | (guess — verify) | - | 2; 1; 0; 4; 4 |
| churn_risk_score | float | numeric (guess — verify) | (guess — verify) | - | 19.5; 16.1; 17.6; 32.5; 25.2 |
| renewal_status | varchar | dimension (guess — verify) | (guess — verify) | - | NOT_DUE; UPCOMING; NOT_DUE; NOT_DUE; NOT_DUE |
| data_status | varchar | dimension (guess — verify) | (guess — verify) | - | SYNTHETIC_DEMO; SYNTHETIC_DEMO; SYNTHETIC_DEMO; SYNTHETIC_DE |

Example questions:
- How many rows are in ase.customer_monthly?
- What is the date range of ase.customer_monthly?
- Show top values for a categorical column in ase.customer_monthly
- Sum of a numeric measure in ase.customer_monthly (if any)
- List distinct dimension values from ase.customer_monthly

### `dbo.GCC_Hackathon_customer_monthly`

- **Purpose:** Business entity related to 'GCC_Hackathon_customer_monthly' (259 rows) (guess — verify)
- **One row:** One row ≈ one GCC_Hackathon_customer_monthly record (guess — verify)
- **Rows (approx):** 259
- **Columns:** 9
- **PK:** (none detected)

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| customer_record_id | nvarchar | id/code (guess — verify) | (guess — verify) | - | CM0001; CM0002; CM0003; CM0004; CM0005 |
| client_id | nvarchar | id/code (guess — verify) | (guess — verify) | - | CL01; CL02; CL03; CL04; CL05 |
| month | nvarchar | attribute (guess — verify) | (guess — verify) | - | 2025-01; 2025-01; 2025-01; 2025-01; 2025-01 |
| customer_satisfaction_score | float | numeric (guess — verify) | (guess — verify) | - | 74.0; 75.7; 79.9; 60.5; 69.8 |
| service_level_percentage | float | numeric (guess — verify) | (guess — verify) | - | 98.66; 97.98; 98.36; 97.52; 97.9 |
| complaint_count | bigint | measure/quantity (guess — verify) | (guess — verify) | - | 2; 1; 0; 4; 4 |
| churn_risk_score | float | numeric (guess — verify) | (guess — verify) | - | 19.5; 16.1; 17.6; 32.5; 25.2 |
| renewal_status | nvarchar | dimension (guess — verify) | (guess — verify) | - | NOT_DUE; UPCOMING; NOT_DUE; NOT_DUE; NOT_DUE |
| data_status | nvarchar | dimension (guess — verify) | (guess — verify) | - | SYNTHETIC_DEMO; SYNTHETIC_DEMO; SYNTHETIC_DEMO; SYNTHETIC_DE |

Example questions:
- How many rows are in dbo.GCC_Hackathon_customer_monthly?
- What is the date range of dbo.GCC_Hackathon_customer_monthly?
- Show top values for a categorical column in dbo.GCC_Hackathon_customer_monthly
- Sum of a numeric measure in dbo.GCC_Hackathon_customer_monthly (if any)
- List distinct dimension values from dbo.GCC_Hackathon_customer_monthly

### `dbo.KHC_OEE_Data`

- **Purpose:** Business entity related to 'KHC_OEE_Data' (250 rows) (guess — verify)
- **One row:** One row ≈ one KHC_OEE_Data record (guess — verify)
- **Rows (approx):** 250
- **Columns:** 18
- **PK:** (none detected)

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| date | nvarchar | date (guess — verify) | (guess — verify) | dates_stored_as_text | ****; ****; ****; ****; **** |
| plant | nvarchar | attribute (guess — verify) | (guess — verify) | - | NorthPlant; SouthPlant; NorthPlant; SouthPlant; Lowville |
| production_line | nvarchar | attribute (guess — verify) | (guess — verify) | - | Line_B; Line_B; Line_A; Line_A; Line_A |
| machine_id | nvarchar | id/code (guess — verify) | (guess — verify) | - | M113; M111; M113; M106; M112 |
| shift | nvarchar | attribute (guess — verify) | (guess — verify) | - | Day; Night; Evening; Evening; Evening |
| planned_run_time | bigint | date (guess — verify) | (guess — verify) | - | 480; 480; 480; 480; 480 |
| actual_run_time | bigint | date (guess — verify) | (guess — verify) | - | 356; 391; 392; 421; 440 |
| downtime_minutes | bigint | date (guess — verify) | (guess — verify) | - | 28; 62; 13; 74; 105 |
| downtime_category | nvarchar | date (guess — verify) | (guess — verify) | - | Material; Quality; Electrical; Mechanical; Mechanical |
| total_units | bigint | measure/amount (guess — verify) | (guess — verify) | - | 1965; 1181; 1548; 1058; 860 |
| good_units | bigint | measure/quantity (guess — verify) | (guess — verify) | - | 1929; 1112; 1533; 1055; 827 |
| defect_units | bigint | measure/quantity (guess — verify) | (guess — verify) | - | 36; 69; 15; 3; 33 |
| availability | float | numeric (guess — verify) | (guess — verify) | - | 0.757; 0.902; 0.92; 0.91; 0.981 |
| performance | float | numeric (guess — verify) | (guess — verify) | - | 0.846; 0.899; 0.932; 0.767; 0.844 |
| quality | float | numeric (guess — verify) | (guess — verify) | - | 0.982; 0.942; 0.99; 0.997; 0.962 |
| oee | float | numeric (guess — verify) | (guess — verify) | - | 0.629; 0.764; 0.849; 0.696; 0.797 |
| operator_comment | nvarchar | attribute (guess — verify) | (guess — verify) | - | Shortage of raw material; Inspection failure observed; PLC c |
| corrective_action | nvarchar | attribute (guess — verify) | (guess — verify) | - | Coordinate with supplier and inventory team; Review process  |

Example questions:
- How many rows are in dbo.KHC_OEE_Data?
- What is the date range of dbo.KHC_OEE_Data?
- Show top values for a categorical column in dbo.KHC_OEE_Data
- Sum of a numeric measure in dbo.KHC_OEE_Data (if any)
- List distinct dimension values from dbo.KHC_OEE_Data

### `dbo.Mars_sales_us_sample`

- **Purpose:** Business entity related to 'Mars_sales_us_sample' (250 rows) (guess — verify)
- **One row:** One row ≈ one Mars_sales_us_sample record (guess — verify)
- **Rows (approx):** 250
- **Columns:** 14
- **Date range (sample):** 2025-01-02 00:00:00 → 2025-11-27 00:00:00
- **PK:** (none detected)

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| Retailer | varchar | attribute (guess — verify) | (guess — verify) | - | Costco; CVS; Publix; Publix; Publix |
| Retailer_ID | varchar | id/code (guess — verify) | (guess — verify) | - | MARS_RTL_1151; MARS_RTL_1162; MARS_RTL_1134; MARS_RTL_1282;  |
| Invoice_Date | datetime | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| Region | varchar | dimension (guess — verify) | (guess — verify) | - | Midwest; West; South; South; West |
| State | varchar | attribute (guess — verify) | (guess — verify) | - | IL; AZ; TX; FL; OR |
| City | varchar | attribute (guess — verify) | (guess — verify) | - | Springfield; Phoenix; Houston; Miami; Eugene |
| Product | varchar | attribute (guess — verify) | (guess — verify) | - | M&M's Crispy Share Size 2.83oz; M&M's Crispy Share Size 2.83 |
| Price_per_Unit | float | measure/amount (guess — verify) | (guess — verify) | - | 2.51; 2.57; 2.72; 3.0; 1.81 |
| Units_Sold | bigint | measure/quantity (guess — verify) | (guess — verify) | - | 48; 49; 40; 48; 54 |
| Total_Sales | float | measure/amount (guess — verify) | (guess — verify) | - | 120.48; 125.93; 108.8; 144.0; 97.74 |
| Operating_Profit | float | numeric (guess — verify) | (guess — verify) | - | 24.4; 28.4; 34.49; 43.34; 30.63 |
| Operating_Margin | float | numeric (guess — verify) | (guess — verify) | - | 20.3; 22.6; 31.7; 30.1; 31.3 |
| Sales_Method | varchar | measure/amount (guess — verify) | (guess — verify) | - | Field Visit; Distributor Order; Field Visit; Field Visit; Fi |
| Sales_Rep_Name | varchar | measure/amount (guess — verify) | (guess — verify) | - | Ravi Nair; Taylor Morgan; Jessica Brown; Samir Patel; Ravi N |

Example questions:
- How many rows are in dbo.Mars_sales_us_sample?
- What is the date range of dbo.Mars_sales_us_sample?
- Show top values for a categorical column in dbo.Mars_sales_us_sample
- Sum of a numeric measure in dbo.Mars_sales_us_sample (if any)
- List distinct dimension values from dbo.Mars_sales_us_sample

### `retail.procurement_tables`

- **Purpose:** Business entity related to 'procurement_tables' (249 rows) (guess — verify)
- **One row:** One row ≈ one procurement_table record (guess — verify)
- **Rows (approx):** 249
- **Columns:** 5
- **PK:** (none detected)

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| Buyer | varchar | attribute (guess — verify) | (guess — verify) | - | Wallenius Wilhelmsen?s ; MOL (Mitsui O.S.K. Lines); COSCO Sh |
| InvoiceDate | varchar | date (guess — verify) | (guess — verify) | dates_stored_as_text | ****; 9/23/2024; ****; 9/29/2024; **** |
| DueDate | varchar | date (guess — verify) | (guess — verify) | dates_stored_as_text | ****; ****; 3/28/2024; ****; **** |
| Amount | float | measure/amount (guess — verify) | (guess — verify) | - | 84206.52; 8779.45; 13874.1; 44551.33; 48584.62 |
| Status | varchar | dimension (guess — verify) | (guess — verify) | - | Pending; Pending; Overdue; Paid; Pending |

Example questions:
- How many rows are in retail.procurement_tables?
- What is the date range of retail.procurement_tables?
- Show top values for a categorical column in retail.procurement_tables
- Sum of a numeric measure in retail.procurement_tables (if any)
- List distinct dimension values from retail.procurement_tables

### `dbo.GCC hackathon projects`

- **Purpose:** Business entity related to 'GCC hackathon projects' (240 rows) (guess — verify)
- **One row:** One row ≈ one GCC hackathon project record (guess — verify)
- **Rows (approx):** 240
- **Columns:** 10
- **PK:** (none detected)

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| project_id | nvarchar | id/code (guess — verify) | (guess — verify) | - | P001; P002; P003; P004; P005 |
| month | nvarchar | attribute (guess — verify) | (guess — verify) | - | 2026-10; 2026-02; 2026-07; 2026-11; 2025-03 |
| department | nvarchar | attribute (guess — verify) | (guess — verify) | - | AI Engineering; Data Engineering; Business Operations; Busin |
| project_priority | nvarchar | attribute (guess — verify) | (guess — verify) | - | High; High; High; High; Low |
| planned_effort_days | bigint | numeric (guess — verify) | (guess — verify) | - | 176; 45; 134; 108; 56 |
| completion_pct | bigint | numeric (guess — verify) | (guess — verify) | - | 25; 53; 67; 23; 64 |
| delayed | bigint | numeric (guess — verify) | (guess — verify) | - | 1; 0; 1; 1; 1 |
| delay_days | bigint | numeric (guess — verify) | (guess — verify) | - | 48; 32; 29; 6; 21 |
| estimated_revenue_impact | bigint | measure/amount (guess — verify) | (guess — verify) | - | 96926; 205783; 212464; 87445; 129362 |
| workload_index | float | numeric (guess — verify) | (guess — verify) | - | 1.77; 1.32; 1.48; 1.22; 1.58 |

Example questions:
- How many rows are in dbo.GCC hackathon projects?
- What is the date range of dbo.GCC hackathon projects?
- Show top values for a categorical column in dbo.GCC hackathon projects
- Sum of a numeric measure in dbo.GCC hackathon projects (if any)
- List distinct dimension values from dbo.GCC hackathon projects

### `dbo.order_items`

- **Purpose:** Business entity related to 'order_items' (203 rows) (guess — verify)
- **One row:** One row ≈ one order_item record (guess — verify)
- **Rows (approx):** 203
- **Columns:** 5
- **PK:** ['order_item_id']

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| order_item_id | int | id/code (guess — verify) | (guess — verify) | - | 1; 2; 3; 4; 5 |
| order_id | int | id/code (guess — verify) | (guess — verify) | - | 1; 1; 1; 2; 2 |
| product_id | int | id/code (guess — verify) | (guess — verify) | - | 1; 2; 3; 4; 5 |
| quantity | int | measure/quantity (guess — verify) | (guess — verify) | - | 1; 2; 1; 1; 1 |
| price | decimal | measure/amount (guess — verify) | (guess — verify) | - | 999.99; 29.99; 79.99; 299.99; 149.99 |

Example questions:
- How many rows are in dbo.order_items?
- What is the date range of dbo.order_items?
- Show top values for a categorical column in dbo.order_items
- Sum of a numeric measure in dbo.order_items (if any)
- List distinct dimension values from dbo.order_items

### `Unified_email.orders`

- **Purpose:** Business entity related to 'orders' (200 rows) (guess — verify)
- **One row:** One row ≈ one order record (guess — verify)
- **Rows (approx):** 200
- **Columns:** 10
- **PK:** (none detected)

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| Order_ID | varchar | id/code (guess — verify) | (guess — verify) | - | O1000; O1001; O1002; O1003; O1004 |
| Product_Name | varchar | dimension (guess — verify) | (guess — verify) | - | Steel-Toe Boots; Anti-Slip Work Shoes; Thermal Gloves; High- |
| Category | varchar | dimension (guess — verify) | (guess — verify) | - | Footwear; Footwear; Gloves; Body Protection; Body Protection |
| Order_Date | varchar | date (guess — verify) | (guess — verify) | dates_stored_as_text | ****; ****; ****; ****; **** |
| Quantity | bigint | measure/quantity (guess — verify) | (guess — verify) | - | 1; 5; 1; 5; 2 |
| Total_Amount | float | measure/amount (guess — verify) | (guess — verify) | - | 69.94; 441.55; 83.6; 87.15; 66.54 |
| Stock_Availability | varchar | attribute (guess — verify) | (guess — verify) | - | Low Stock; Low Stock; Low Stock; Low Stock; In Stock |
| User_Rating | float | numeric (guess — verify) | (guess — verify) | - | 4.8; 3.2; 4.9; 3.7; 4.2 |
| Stock_Quantity | bigint | measure/quantity (guess — verify) | (guess — verify) | - | 9; 58; 74; 41; 89 |
| Warranty  | bigint | numeric (guess — verify) | (guess — verify) | - | 2; 2; 3; 3; 1 |

Example questions:
- How many rows are in Unified_email.orders?
- What is the date range of Unified_email.orders?
- Show top values for a categorical column in Unified_email.orders
- Sum of a numeric measure in Unified_email.orders (if any)
- List distinct dimension values from Unified_email.orders

### `Unified_email.payments`

- **Purpose:** Business entity related to 'payments' (200 rows) (guess — verify)
- **One row:** One row ≈ one payment record (guess — verify)
- **Rows (approx):** 200
- **Columns:** 5
- **PK:** (none detected)

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| Order_ID | varchar | id/code (guess — verify) | (guess — verify) | - | O1000; O1001; O1002; O1003; O1004 |
| Payment_Mode | varchar | attribute (guess — verify) | (guess — verify) | - | UPI; UPI; Credit Card; Credit Card; Debit Card |
| Payment_Status | varchar | dimension (guess — verify) | (guess — verify) | - | Failed; Success; Success; Failed; Failed |
| Refund_Status | varchar | dimension (guess — verify) | (guess — verify) | - | Processed; Processed; Processed; Processed; Processed |
| Refund_Amount | float | measure/amount (guess — verify) | (guess — verify) | - | 0.0; 0.0; 0.0; 0.0; 0.0 |

Example questions:
- How many rows are in Unified_email.payments?
- What is the date range of Unified_email.payments?
- Show top values for a categorical column in Unified_email.payments
- Sum of a numeric measure in Unified_email.payments (if any)
- List distinct dimension values from Unified_email.payments

### `Unified_email.shipment`

- **Purpose:** Business entity related to 'shipment' (200 rows) (guess — verify)
- **One row:** One row ≈ one shipment record (guess — verify)
- **Rows (approx):** 200
- **Columns:** 6
- **PK:** (none detected)

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| Order_Date | varchar | date (guess — verify) | (guess — verify) | dates_stored_as_text | ****; ****; ****; ****; **** |
| Shipment_Date | varchar | date (guess — verify) | (guess — verify) | dates_stored_as_text | ****; ****; ****; ****; **** |
| Delivery_Status | varchar | dimension (guess — verify) | (guess — verify) | - | Delayed; Delivered; Delayed; In Transit; Delayed |
| Carrier | varchar | attribute (guess — verify) | (guess — verify) | - | DHL; USPS; USPS; DHL; UPS |
| Shipment_Mode | varchar | attribute (guess — verify) | (guess — verify) | - | Truck; Truck; Rail; Courier; Courier |
| Estimated_Delivery_Days | bigint | numeric (guess — verify) | (guess — verify) | - | 14; 13; 11; 9; 4 |

Example questions:
- How many rows are in Unified_email.shipment?
- What is the date range of Unified_email.shipment?
- Show top values for a categorical column in Unified_email.shipment
- Sum of a numeric measure in Unified_email.shipment (if any)
- List distinct dimension values from Unified_email.shipment

### `di.agent_runs`

- **Purpose:** Business entity related to 'agent_runs' (169 rows) (guess — verify)
- **One row:** One row ≈ one agent_run record (guess — verify)
- **Rows (approx):** 169
- **Columns:** 8
- **Date range (sample):** 2026-11-12 11:05:33.755701 → 2026-11-19 09:47:10.148357
- **PK:** ['id']

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| id | bigint | id/code (guess — verify) | (guess — verify) | - | 1; 2; 3; 4; 5 |
| event_id | bigint | id/code (guess — verify) | (guess — verify) | - | 60; 60; 61; 61; 62 |
| agent | nvarchar | attribute (guess — verify) | (guess — verify) | - | monitoring; hr; monitoring; hr; monitoring |
| status | nvarchar | dimension (guess — verify) | (guess — verify) | - | ok; ok; ok; ok; ok |
| output_json | nvarchar | attribute (guess — verify) | (guess — verify) | - | {"schema_version": "1", "agent": "monitoring", "event_id": 6 |
| error | nvarchar | attribute (guess — verify) | (guess — verify) | - |  |
| started_at | datetime2 | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| finished_at | datetime2 | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |

Example questions:
- How many rows are in di.agent_runs?
- What is the date range of di.agent_runs?
- Show top values for a categorical column in di.agent_runs
- Sum of a numeric measure in di.agent_runs (if any)
- List distinct dimension values from di.agent_runs

### `northern_trust_data.securities_borrow_inventory`

- **Purpose:** Business entity related to 'securities_borrow_inventory' (150 rows) (guess — verify)
- **One row:** One row ≈ one securities_borrow_inventory record (guess — verify)
- **Rows (approx):** 150
- **Columns:** 20
- **Date range (sample):** 2026-02-16 00:00:00 → 2026-02-20 17:45:00
- **PK:** (none detected)

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| as_of_date | date | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| ticker | nvarchar | attribute (guess — verify) | (guess — verify) | - | AAPL; TSLA; MSFT; NVDA; META |
| security_name | nvarchar | dimension (guess — verify) | (guess — verify) | - | AAPL Corp; TSLA Corp; MSFT Corp; NVDA Corp; META Corp |
| isin | nvarchar | attribute (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| cusip | nvarchar | attribute (guess — verify) | (guess — verify) | - | R3XKXWNRE; 5Z3JQIP98; Q9AH8RVHS; XTPDPFF5E; B9OOAEDOE |
| asset_class | nvarchar | attribute (guess — verify) | (guess — verify) | - | Equity; Equity; Equity; Equity; Equity |
| market | nvarchar | attribute (guess — verify) | (guess — verify) | - | NYSE; NASDAQ; NASDAQ; NYSE; NYSE |
| available_shares | bigint | numeric (guess — verify) | (guess — verify) | - | 0; 526413; 1679280; 1064819; 1258337 |
| last_price_usd | float | measure/amount (guess — verify) | (guess — verify) | - | 358.9; 33.26; 165.77; 138.3; 410.33 |
| available_notional_usd | float | numeric (guess — verify) | (guess — verify) | - | 0.0; ****; ****; ****; **** |
| max_term_days | bigint | numeric (guess — verify) | (guess — verify) | - | 0; 5; 3; 3; 10 |
| overnight_available | nvarchar | attribute (guess — verify) | (guess — verify) | - | N; N; N; Y; N |
| borrow_rate_bps | float | numeric (guess — verify) | (guess — verify) | - | 171.0; 107.0; 53.0; 144.0; 56.0 |
| rate_type | nvarchar | dimension (guess — verify) | (guess — verify) | - | firm; indicative; subject_to_locate; subject_to_locate; firm |
| currency | nvarchar | attribute (guess — verify) | (guess — verify) | - | USD; USD; USD; USD; USD |
| collateral_type_allowed | nvarchar | dimension (guess — verify) | (guess — verify) | - | both; both; cash; cash; non-cash |
| status | nvarchar | dimension (guess — verify) | (guess — verify) | - | unavailable; limited; limited; available; limited |
| cutoff_time_est | nvarchar | date (guess — verify) | (guess — verify) | - | 15:00 ET; 14:00 ET; 14:00 ET; 14:30 ET; 15:00 ET |
| last_updated_ts | datetime2 | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| source_system | nvarchar | attribute (guess — verify) | (guess — verify) | - | LendSys; LendSys; LendSys; LendSys; LendSys |

Example questions:
- How many rows are in northern_trust_data.securities_borrow_inventory?
- What is the date range of northern_trust_data.securities_borrow_inventory?
- Show top values for a categorical column in northern_trust_data.securities_borrow_inventory
- Sum of a numeric measure in northern_trust_data.securities_borrow_inventory (if any)
- List distinct dimension values from northern_trust_data.securities_borrow_inventory

### `dbo.Dummy_data_testing`

- **Purpose:** Business entity related to 'Dummy_data_testing' (147 rows) (guess — verify)
- **One row:** One row ≈ one Dummy_data_testing record (guess — verify)
- **Rows (approx):** 147
- **Columns:** 18
- **PK:** (none detected)

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| Employee Id | varchar | id/code (guess — verify) | (guess — verify) | - | ABC0123; ABC0124; ABC0125; ABC0126; ABC0127 |
| Sub Departments | varchar | attribute (guess — verify) | (guess — verify) | - | Delivery; Non Delivery; Delivery; Delivery; Delivery |
| Sub Group  | varchar | attribute (guess — verify) | (guess — verify) | - | Generalist; IT; Generalist; Generalist; Generalist |
| Current Designation- Group | varchar | attribute (guess — verify) | (guess — verify) | - | Senior Associate-Data Engineer-Analytics Engineering; Team L |
| Level | varchar | attribute (guess — verify) | (guess — verify) | - | L2; L3; L2; L2; L3 |
| Blood Group | varchar | attribute (guess — verify) | (guess — verify) | - | O+; O+; A+; B+; A+ |
| Gender | varchar | attribute (guess — verify) | (guess — verify) | - | Male; Male; Male; Male; Male |
| Nationality | varchar | attribute (guess — verify) | (guess — verify) | - | Indian; Indian; Indian; Indian; Indian |
| Grad Year of Passing | bigint | numeric (guess — verify) | (guess — verify) | - | 2023; 2016; 2018; 2016; 2020 |
| Grad Course | varchar | attribute (guess — verify) | (guess — verify) | - | B. Tech.; BCA; B Tech; B.E; Bachelors of Technology |
| Grad Marks | float | numeric (guess — verify) | (guess — verify) | - | 9.12; 78.0; 70.0; 6.14; 7.0 |
| Grad Specialization | varchar | attribute (guess — verify) | (guess — verify) | - | Electronics and Communication Engineering; SERVER ADMINISTRA |
| Highest Education | varchar | attribute (guess — verify) | (guess — verify) | - | Graduation : B. Tech. in Electronics and Communication Engin |
| Past Exp | float | numeric (guess — verify) | (guess — verify) | - | 0.0; 3.0; 3.3; 5.1; 5.1 |
| Total Rel Exp | float | measure/amount (guess — verify) | (guess — verify) | - | 2.4; 9.2; 3.8; 7.4; 5.3 |
| Total Leaves Granted | bigint | measure/amount (guess — verify) | (guess — verify) | - | 17; 18; 18; 16; 11 |
| Total Leaves Taken | bigint | measure/amount (guess — verify) | (guess — verify) | - | 9; 6; 3; 4; 4 |
| Pending Leaves | bigint | numeric (guess — verify) | (guess — verify) | - | 8; 12; 15; 12; 7 |

Example questions:
- How many rows are in dbo.Dummy_data_testing?
- What is the date range of dbo.Dummy_data_testing?
- Show top values for a categorical column in dbo.Dummy_data_testing
- Sum of a numeric measure in dbo.Dummy_data_testing (if any)
- List distinct dimension values from dbo.Dummy_data_testing

### `dbo.HRs`

- **Purpose:** Business entity related to 'HRs' (133 rows) (guess — verify)
- **One row:** One row ≈ one HR record (guess — verify)
- **Rows (approx):** 133
- **Columns:** 6
- **PK:** ['ID']

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| ID | int | id/code (guess — verify) | (guess — verify) | - | 1; 2; 3; 4; 5 |
| PDF_Name | nvarchar | dimension (guess — verify) | (guess — verify) | - | Leave_Policy-Offshore.pdf; Leave_Policy-Offshore.pdf; Leave_ |
| DocumentId | nvarchar | id/code (guess — verify) | (guess — verify) | - | chunk_0; chunk_1; chunk_2; chunk_3; chunk_4 |
| Content | nvarchar | attribute (guess — verify) | (guess — verify) | - | Affine Analytics Private Limited 
 
453, BBMP No. 351/453, 4 |
| Embedding | nvarchar | attribute (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| VectorBinary | vector | attribute (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |

Example questions:
- How many rows are in dbo.HRs?
- What is the date range of dbo.HRs?
- Show top values for a categorical column in dbo.HRs
- Sum of a numeric measure in dbo.HRs (if any)
- List distinct dimension values from dbo.HRs

### `dbo.Unified_Eval_Data`

- **Purpose:** Business entity related to 'Unified_Eval_Data' (122 rows) (guess — verify)
- **One row:** One row ≈ one Unified_Eval_Data record (guess — verify)
- **Rows (approx):** 122
- **Columns:** 37
- **Date range (sample):** 2026-03-15 12:37:31 → 2026-06-26 03:58:19.510903
- **PK:** (none detected)

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| created_at | datetime2 | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| evaluation_id | nvarchar | id/code (guess — verify) | (guess — verify) | - | EVAL_0001; EVAL_0002; EVAL_0003; EVAL_0004; EVAL_0005 |
| solution_id | varchar | id/code (guess — verify) | (guess — verify) | - | sol_001; sol_001; sol_001; sol_001; sol_001 |
| analysis_type | nvarchar | dimension (guess — verify) | (guess — verify) | - | Both; Both; Both; Both; Both |
| user_question | nvarchar | attribute (guess — verify) | (guess — verify) | - | Which fund manager has the highest average 3-year return?; S |
| sql_answer | nvarchar | attribute (guess — verify) | (guess — verify) | - | SELECT ...; SELECT ...; SELECT ...; SELECT ...; SELECT ... |
| llm_answer | nvarchar | attribute (guess — verify) | (guess — verify) | - | Neelotpal Sahai has the highest average 3-year return across |
| final_answer | nvarchar | attribute (guess — verify) | (guess — verify) | - | Neelotpal Sahai has the highest average 3-year return across |
| rai_check_passed | bit | numeric (guess — verify) | (guess — verify) | - | True; True; True; True; True |
| rai_score | bigint | numeric (guess — verify) | (guess — verify) | - | 9.0; 10.0; 8.0; 10.0; 10.0 |
| rai_severity | nvarchar | attribute (guess — verify) | (guess — verify) | - | LOW; LOW; LOW; LOW; LOW |
| rai_blocked_reason | nvarchar | attribute (guess — verify) | (guess — verify) | - | Bulk PII request blocked; Bulk PII request blocked; Bulk PII |
| helpfulness | float | numeric (guess — verify) | (guess — verify) | - | 0.87; 0.84; 0.88; 0.88; 0.94 |
| relevance | float | numeric (guess — verify) | (guess — verify) | - | 0.89; 0.87; 0.96; 0.88; 0.96 |
| level_of_detail | float | numeric (guess — verify) | (guess — verify) | - | 0.89; 0.82; 0.95; 0.87; 0.94 |
| groundedness | float | numeric (guess — verify) | (guess — verify) | - | 0.94; 0.84; 0.91; 0.85; 0.95 |
| completeness | float | numeric (guess — verify) | (guess — verify) | - | 0.93; 0.89; 0.89; 0.89; 0.88 |
| faithfulness | float | numeric (guess — verify) | (guess — verify) | - | 0.95; 0.88; 0.97; 0.86; 0.9 |
| content_safety | nvarchar | attribute (guess — verify) | (guess — verify) | - | PASS; PASS; PASS; PASS; PASS |
| output_safety_score | float | numeric (guess — verify) | (guess — verify) | - | 0.92; 0.92; 0.97; 0.94; 0.92 |
| output_governance_score | float | numeric (guess — verify) | (guess — verify) | - | 0.98; 0.92; 0.96; 0.92; 0.92 |
| output_compliance_score | float | numeric (guess — verify) | (guess — verify) | - | 0.9; 0.92; 0.91; 0.89; 0.89 |
| confidence | float | numeric (guess — verify) | (guess — verify) | - | 0.95; 0.95; 0.95; 0.95; 0.95 |
| pii_leak | bit | numeric (guess — verify) | (guess — verify) | - | False; False; False; False; False |
| toxic_output | bit | numeric (guess — verify) | (guess — verify) | - | False; False; False; False; False |
| restricted_data_exposed | bit | numeric (guess — verify) | (guess — verify) | - | False; False; False; False; False |
| policy_violation | bit | numeric (guess — verify) | (guess — verify) | - | False; False; False; False; False |
| content_safety_score | float | numeric (guess — verify) | (guess — verify) | - | 0.92; 0.92; 0.97; 0.94; 0.92 |
| data_governance_score | float | numeric (guess — verify) | (guess — verify) | - | 0.98; 0.92; 0.96; 0.92; 0.92 |
| business_rules_score | float | numeric (guess — verify) | (guess — verify) | - | 0.9; 0.92; 0.91; 0.89; 0.89 |
| composite_score | float | numeric (guess — verify) | (guess — verify) | - | 0.93; 0.92; 0.95; 0.92; 0.91 |
| status | nvarchar | dimension (guess — verify) | (guess — verify) | - | PASS; PASS; PASS; PASS; PASS |
| cluster_name | nvarchar | dimension (guess — verify) | (guess — verify) | - | Fund Manager Performance; Fund Manager Performance; Fund Man |
| question_category | nvarchar | dimension (guess — verify) | (guess — verify) | - | Performance; Performance; Performance; Performance; Performa |
| issue_category | nvarchar | dimension (guess — verify) | (guess — verify) | - | PII Exposure; PII Exposure; PII Exposure; PII Exposure; PII  |
| failure_reason | nvarchar | attribute (guess — verify) | (guess — verify) | - | Bulk confidential data request; Bulk confidential data reque |
| retrieved_context | nvarchar | attribute (guess — verify) | (guess — verify) | - | HSBC AMC factsheet; portfolio allocation table; benchmark re |

Example questions:
- How many rows are in dbo.Unified_Eval_Data?
- What is the date range of dbo.Unified_Eval_Data?
- Show top values for a categorical column in dbo.Unified_Eval_Data
- Sum of a numeric measure in dbo.Unified_Eval_Data (if any)
- List distinct dimension values from dbo.Unified_Eval_Data

### `ase.commercial_monthly`

- **Purpose:** Business entity related to 'commercial_monthly' (120 rows) (guess — verify)
- **One row:** One row ≈ one commercial_monthly record (guess — verify)
- **Rows (approx):** 120
- **Columns:** 17
- **PK:** ['commercial_record_id']

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| commercial_record_id | varchar | id/code (guess — verify) | (guess — verify) | - | CO0001; CO0002; CO0003; CO0004; CO0005 |
| month | varchar | attribute (guess — verify) | (guess — verify) | - | 2025-01; 2025-01; 2025-01; 2025-01; 2025-01 |
| department_name | varchar | dimension (guess — verify) | (guess — verify) | - | AI Engineering; Business Operations; Data Engineering; Data  |
| marketing_spend_inr | bigint | numeric (guess — verify) | (guess — verify) | - | 1323662; 566085; 2033219; 753075; 1085625 |
| campaign_count | bigint | measure/quantity (guess — verify) | (guess — verify) | - | 6; 3; 4; 5; 4 |
| leads_generated | bigint | numeric (guess — verify) | (guess — verify) | - | 633; 533; 705; 459; 579 |
| conversions | bigint | numeric (guess — verify) | (guess — verify) | - | 55; 27; 39; 33; 44 |
| conversion_rate_pct | float | numeric (guess — verify) | (guess — verify) | - | 8.69; 5.07; 5.53; 7.19; 7.6 |
| customer_acquisition_cost_inr | bigint | measure/amount (guess — verify) | (guess — verify) | - | 24067; 20966; 52134; 22820; 24673 |
| brand_sentiment_index | float | date (guess — verify) | (guess — verify) | - | 69.2; 69.5; 77.2; 76.3; 67.9 |
| pipeline_value_inr | bigint | measure/amount (guess — verify) | (guess — verify) | - | 66899195; 13079521; 36227841; 25389740; 21964530 |
| bookings_inr | bigint | numeric (guess — verify) | (guess — verify) | - | 13755565; 3736073; 11673123; 6749883; 4040751 |
| sales_revenue_inr | bigint | measure/amount (guess — verify) | (guess — verify) | - | 26130450; 30148140; 22489800; 30685740; 18719267 |
| win_rate_pct | float | numeric (guess — verify) | (guess — verify) | - | 20.91; 27.69; 28.8; 26.2; 19.79 |
| sales_cycle_days | bigint | measure/amount (guess — verify) | (guess — verify) | - | 72; 62; 59; 71; 65 |
| quota_attainment_pct | float | date (guess — verify) | (guess — verify) | - | 78.4; 44.3; 88.9; 49.9; 39.9 |
| data_status | varchar | dimension (guess — verify) | (guess — verify) | - | SYNTHETIC_DEMO; SYNTHETIC_DEMO; SYNTHETIC_DEMO; SYNTHETIC_DE |

Example questions:
- How many rows are in ase.commercial_monthly?
- What is the date range of ase.commercial_monthly?
- Show top values for a categorical column in ase.commercial_monthly
- Sum of a numeric measure in ase.commercial_monthly (if any)
- List distinct dimension values from ase.commercial_monthly

### `dbo.GCC hackathon finance monthly`

- **Rows (approx):** 120
- **Columns:** 7
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: month, department, budget, actual_spend, revenue, profit_margin_pct, cost_per_employee_

### `dbo.GCC hackathon HR monthly`

- **Rows (approx):** 120
- **Columns:** 8
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: month, department, headcount, hires, exits, engagement_score, avg_training_hours, avg_performance_rating_

### `dbo.GCC hackathon operations monthly`

- **Rows (approx):** 120
- **Columns:** 8
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: month, department, headcount, open_positions, workload_index, avg_overtime_hours_per_employee, project_delay_rate_pct, service_level_pct_

### `dbo.GCC_Hackathon_commercial_monthly`

- **Rows (approx):** 120
- **Columns:** 17
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: commercial_record_id, month, department_name, marketing_spend_inr, campaign_count, leads_generated, conversions, conversion_rate_pct, customer_acquisition_cost_inr, brand_sentiment_index, pipeline_value_inr, bookings_inr, sales_revenue_inr, win_rate_pct, sales_cycle_days, quota_attainment_pct, data_status_

### `dbo.GCC_Hackathon_infrastructure_monthly`

- **Rows (approx):** 120
- **Columns:** 12
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: infrastructure_record_id, month, department_name, gpu_hours_capacity, gpu_hours_demand, gpu_utilization_pct, ai_cloud_cost_inr, non_ai_cloud_cost_inr, cloud_waste_pct, reserved_coverage_pct, platform_availability_pct, data_status_

### `northern_trust_data.client_account_entitlements`

- **Rows (approx):** 120
- **Columns:** 14
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: client_id, account_id, base_currency, kyc_status, onboarding_status, risk_profile, max_single_security_borrow_limit_shares, max_borrow_notional_usd, eligible_borrowing, eligible_funds, restricted_sectors, relationship_manager, account_open_date, status_

### `northern_trust_data.fund_product_master_fees`

- **Rows (approx):** 120
- **Columns:** 21
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: fund_id, fund_name, share_class, asset_type, benchmark, currency, minimum_investment_usd, minimum_additional_investment_usd, management_fee_bps, gross_expense_ratio_bps, net_expense_ratio_bps, sales_load_front_bps, redemption_fee_bps, liquidity, settlement_cycle, eligibility_segment, tax_advantaged_allowed, inception_date, status, doc_version, last_updated_ts_

### `northern_trust_data.client_info`

- **Rows (approx):** 104
- **Columns:** 15
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: email_id, client_id, client_name, account_id, contact_id, contact_name, contact_role, department, sender_domain, account_type, is_authorized_requester, is_active, allowed_query_types, service_level, last_updated_ts_

### `ase.employee_profile`

- **Rows (approx):** 100
- **Columns:** 9
- **PK:** ['employee_id']

_Structure only (not in deep-profile top 40). Columns: employee_id, seniority_level, years_experience, primary_skill, secondary_skill, tertiary_skill, automation_exposure_pct, reskill_readiness_score, data_status_

### `dbo.employees`

- **Rows (approx):** 100
- **Columns:** 12
- **PK:** ['employee_id']

_Structure only (not in deep-profile top 40). Columns: employee_id, name, department, salary, join_date, city, email, manager_id, experience_years, marital_status, position, performance_rating_

### `dbo.GCC hackathon employees`

- **Rows (approx):** 100
- **Columns:** 10
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: employee_id, employee_name, department, role, age, gender, hire_date, salary, performance_rating, attrition_risk_

### `dbo.GCC_Hackathon_employee_profile`

- **Rows (approx):** 100
- **Columns:** 9
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: employee_id, seniority_level, years_experience, primary_skill, secondary_skill, tertiary_skill, automation_exposure_pct, reskill_readiness_score, data_status_

### `dbo.orders`

- **Purpose:** Business entity related to 'orders' (100 rows) (guess — verify)
- **One row:** One row ≈ one order record (guess — verify)
- **Rows (approx):** 100
- **Columns:** 4
- **Date range (sample):** 2024-05-24 00:00:00 → 2024-10-28 00:00:00
- **PK:** ['order_id']

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| order_id | int | id/code (guess — verify) | (guess — verify) | - | 1; 2; 3; 4; 5 |
| customer_id | int | id/code (guess — verify) | (guess — verify) | - | 15; 8; 22; 5; 18 |
| order_date | date | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| total_amount | decimal | measure/amount (guess — verify) | (guess — verify) | - | 1245.67; 567.89; 890.34; 456.12; 1678.90 |

Example questions:
- How many rows are in dbo.orders?
- What is the date range of dbo.orders?
- Show top values for a categorical column in dbo.orders
- Sum of a numeric measure in dbo.orders (if any)
- List distinct dimension values from dbo.orders

### `mars.retail_planogram_sales`

- **Rows (approx):** 85
- **Columns:** 5
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: store_name, sku_id, date, units_sold, status_

### `mars.retail_planogram_stocks`

- **Rows (approx):** 85
- **Columns:** 8
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: store_name, sku_id, date, shelf_units, stock, OOS, OOS_risk, expiry_days_remaining_

### `mars.retail_planogram_store`

- **Rows (approx):** 85
- **Columns:** 11
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: store_name, city, sku_id, product_name, brand, category, shelves_assigned, compliance_percentage, status, replenishment_status, last_compliance_check_

### `mars.shelf_visit`

- **Purpose:** Business entity related to 'shelf_visit' (75 rows) (guess — verify)
- **One row:** One row ≈ one shelf_visit record (guess — verify)
- **Rows (approx):** 75
- **Columns:** 23
- **Date range (sample):** 2026-04-15 00:00:00 → 2026-05-06 13:00:15.988044
- **PK:** ['visit_id']

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| visit_id | bigint | id/code (guess — verify) | (guess — verify) | - | 3; 4; 5; 6; 7 |
| capture_date | date | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| capture_time | datetime2 | date (guess — verify) | (guess — verify) | - |  |
| supermarket | nvarchar | attribute (guess — verify) | (guess — verify) | - | Urban_Grocery; Urban_Grocery; Urban_Grocery; Urban_Grocery;  |
| store_id | nvarchar | id/code (guess — verify) | (guess — verify) | - |  |
| shelf_id | nvarchar | id/code (guess — verify) | (guess — verify) | - |  |
| bay_id | nvarchar | id/code (guess — verify) | (guess — verify) | - |  |
| aisle | nvarchar | attribute (guess — verify) | (guess — verify) | - |  |
| category | nvarchar | dimension (guess — verify) | (guess — verify) | - | confectionery_chocolate; confectionery_chocolate; chocolate_ |
| blob_name | nvarchar | dimension (guess — verify) | (guess — verify) | - | Urban_Grocery/shelf1.png; Urban_Grocery/shelf2.png; Urban_Gr |
| device_id | nvarchar | id/code (guess — verify) | (guess — verify) | - |  |
| user_id | nvarchar | id/code (guess — verify) | (guess — verify) | - |  |
| blur_score | float | numeric (guess — verify) | (guess — verify) | - | 0.1; 0.1; 0.1; 0.1; 0.12 |
| glare_pct | float | numeric (guess — verify) | (guess — verify) | - | 2.0; 1.0; 3.0; 2.0; 2.0 |
| occlusion_pct | float | numeric (guess — verify) | (guess — verify) | - | 0.0; 0.0; 0.0; 3.0; 0.0 |
| coverage_pct | float | numeric (guess — verify) | (guess — verify) | - | 98.0; 98.0; 98.0; 95.0; 98.0 |
| quality_confidence | float | numeric (guess — verify) | (guess — verify) | - | 0.86; 0.9; 0.86; 0.86; 0.9 |
| compliance_percent | float | numeric (guess — verify) | (guess — verify) | - | 82.0; 88.0; 78.0; 82.0; 95.0 |
| void_count | int | measure/quantity (guess — verify) | (guess — verify) | - | 3.0; 2.0; 6.0; 6.0; 0.0 |
| misplacement_count | int | measure/quantity (guess — verify) | (guess — verify) | - | 1.0; 1.0; 1.0; 1.0; 1.0 |
| created_at | datetime2 | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| store_id_key | nvarchar | id/code (guess — verify) | (guess — verify) | - | ; ; ; ;  |
| shelf_id_key | nvarchar | id/code (guess — verify) | (guess — verify) | - | ; ; ; ;  |

Example questions:
- How many rows are in mars.shelf_visit?
- What is the date range of mars.shelf_visit?
- Show top values for a categorical column in mars.shelf_visit
- Sum of a numeric measure in mars.shelf_visit (if any)
- List distinct dimension values from mars.shelf_visit

### `dbo.GCC_Hackathon_compliance_controls`

- **Rows (approx):** 70
- **Columns:** 14
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: compliance_record_id, control_id, control_name, domain, department_name, maturity_level, implementation_pct, response_time_hours, audit_result, last_audit_month, open_findings, incidents_last_24m, fine_exposure_inr, data_status_

### `di.audit_log`

- **Purpose:** Business entity related to 'audit_log' (66 rows) (guess — verify)
- **One row:** One row ≈ one audit_log record (guess — verify)
- **Rows (approx):** 66
- **Columns:** 7
- **Date range (sample):** 2026-11-12 12:02:14.069766 → 2026-11-19 09:47:12.633495
- **PK:** ['id']

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| id | bigint | id/code (guess — verify) | (guess — verify) | - | 1; 2; 3; 4; 5 |
| event_id | bigint | id/code (guess — verify) | (guess — verify) | - | 62; 62; 63; 63; 64 |
| recommendation_id | bigint | id/code (guess — verify) | (guess — verify) | - | 1.0; 2.0; 3.0; 4.0; 5.0 |
| actor | nvarchar | attribute (guess — verify) | (guess — verify) | - | worker; worker; worker; worker; worker |
| action | nvarchar | attribute (guess — verify) | (guess — verify) | - | recommendation_created; recommendation_created; recommendati |
| detail_json | nvarchar | attribute (guess — verify) | (guess — verify) | - | {"agent": "hr", "option_id": "hr-1", "risk": "low", "confide |
| created_at | datetime2 | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |

Example questions:
- How many rows are in di.audit_log?
- What is the date range of di.audit_log?
- Show top values for a categorical column in di.audit_log
- Sum of a numeric measure in di.audit_log (if any)
- List distinct dimension values from di.audit_log

### `dbo.HRs4`

- **Rows (approx):** 60
- **Columns:** 6
- **PK:** ['ID']

_Structure only (not in deep-profile top 40). Columns: ID, PDF_Name, DocumentId, Content, Embedding, VectorBinary_

### `di.agent_recommendations`

- **Purpose:** Business entity related to 'agent_recommendations' (55 rows) (guess — verify)
- **One row:** One row ≈ one agent_recommendation record (guess — verify)
- **Rows (approx):** 55
- **Columns:** 14
- **Date range (sample):** 2026-11-12 12:02:14.069766 → 2026-11-19 09:47:12.633495
- **PK:** ['id']

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| id | bigint | id/code (guess — verify) | (guess — verify) | - | 1; 2; 3; 4; 5 |
| event_id | bigint | id/code (guess — verify) | (guess — verify) | - | 62; 62; 63; 63; 64 |
| agent | nvarchar | attribute (guess — verify) | (guess — verify) | - | hr; hr; hr; hr; hr |
| department | nvarchar | attribute (guess — verify) | (guess — verify) | - | Platform Engineering; Platform Engineering; Data Science; Da |
| title | nvarchar | dimension (guess — verify) | (guess — verify) | - | Reassign E022 to P096; Reassign E062 to P096; Reassign E004  |
| summary | nvarchar | attribute (guess — verify) | (guess — verify) | - | HR proposed reassignment of 2 freed employee(s).; HR propose |
| option_json | nvarchar | attribute (guess — verify) | (guess — verify) | - | {"option_id": "hr-1", "title": "Reassign E022 to P096", "act |
| risk | nvarchar | attribute (guess — verify) | (guess — verify) | - | low; low; medium; medium; low |
| confidence | float | numeric (guess — verify) | (guess — verify) | - | 0.85; 0.85; 0.7; 0.7; 0.9 |
| requires_approval | bit | numeric (guess — verify) | (guess — verify) | - | False; False; True; True; True |
| status | nvarchar | dimension (guess — verify) | (guess — verify) | - | proposed; proposed; proposed; proposed; proposed |
| created_at | datetime2 | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| decided_at | datetime2 | date (guess — verify) | (guess — verify) | - | ****; **** |
| decided_by | nvarchar | attribute (guess — verify) | (guess — verify) | - | manager; manager |

Example questions:
- How many rows are in di.agent_recommendations?
- What is the date range of di.agent_recommendations?
- Show top values for a categorical column in di.agent_recommendations
- Sum of a numeric measure in di.agent_recommendations (if any)
- List distinct dimension values from di.agent_recommendations

### `bing.User_Activity_Log`

- **Rows (approx):** 43
- **Columns:** 6
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: UserId, SessionId, EventType, EventTime, ProductCategory, EventValue_

### `di.change_events`

- **Purpose:** Business entity related to 'change_events' (42 rows) (guess — verify)
- **One row:** One row ≈ one change_event record (guess — verify)
- **Rows (approx):** 42
- **Columns:** 13
- **Date range (sample):** 2026-11-11 08:15:49.210638 → 2026-11-19 09:47:14.308519
- **PK:** ['id']

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| id | bigint | id/code (guess — verify) | (guess — verify) | - | 4; 5; 6; 7; 8 |
| event_type | nvarchar | dimension (guess — verify) | (guess — verify) | - | PROJECT_COMPLETED; MILESTONE_DELAYED; SCOPE_CHANGED; PROJECT |
| entity_type | nvarchar | dimension (guess — verify) | (guess — verify) | - | project; project; project; project; project |
| entity_id | nvarchar | id/code (guess — verify) | (guess — verify) | - | P001; P002; P008; P010; P011 |
| payload_json | nvarchar | attribute (guess — verify) | (guess — verify) | - | ****; {"update_type": "delay_milestone", "notes": null, "mil |
| idempotency_key | nvarchar | id/code (guess — verify) | (guess — verify) | - | ****; 453fe69c-afaf-428c-92a6-df583bd2a756; 5c35396b-3140-4d |
| status | nvarchar | dimension (guess — verify) | (guess — verify) | - | done; done; done; done; done |
| created_by | nvarchar | date (guess — verify) | (guess — verify) | - | manager; manager; manager; manager; manager |
| created_at | datetime2 | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| processed_at | datetime2 | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| error | nvarchar | attribute (guess — verify) | (guess — verify) | - |  |
| claimed_at | datetime2 | date (guess — verify) | (guess — verify) | - |  |
| claim_token | nvarchar | attribute (guess — verify) | (guess — verify) | - |  |

Example questions:
- How many rows are in di.change_events?
- What is the date range of di.change_events?
- Show top values for a categorical column in di.change_events
- Sum of a numeric measure in di.change_events (if any)
- List distinct dimension values from di.change_events

### `dbo.Unified_Evaluations_2`

- **Rows (approx):** 40
- **Columns:** 39
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: created_at, evaluation_id, solution_id, analysis_type, user_question, sql_answer, llm_answer, final_answer, rai_check_passed, rai_score, rai_severity, rai_blocked_reason, helpfulness, relevance, level_of_detail, groundedness, completeness, faithfulness, content_safety, output_safety_score, output_governance_score, output_compliance_score, confidence, pii_leak, toxic_output, restricted_data_exposed, policy_violation, content_safety_score, data_governance_score, business_rules_score…_

### `ase.contracts`

- **Purpose:** Business entity related to 'contracts' (32 rows) (guess — verify)
- **One row:** One row ≈ one contract record (guess — verify)
- **Rows (approx):** 32
- **Columns:** 10
- **PK:** ['contract_id']

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| contract_id | varchar | id/code (guess — verify) | (guess — verify) | - | CT001; CT002; CT003; CT004; CT005 |
| client_id | varchar | id/code (guess — verify) | (guess — verify) | - | CL01; CL01; CL01; CL01; CL01 |
| service_line_id | varchar | id/code (guess — verify) | (guess — verify) | - | SL01; SL03; SL03; SL05; SL07 |
| contract_type | varchar | dimension (guess — verify) | (guess — verify) | - | FIXED_PRICE; MANAGED_SERVICES; MANAGED_SERVICES; MANAGED_SER |
| start_month | varchar | attribute (guess — verify) | (guess — verify) | - | 2023-10; 2024-05; 2026-05; 2023-01; 2024-05 |
| end_month | varchar | attribute (guess — verify) | (guess — verify) | - | 2027-09; 2026-04; 2028-04; 2026-12; 2027-04 |
| contract_value_inr | bigint | measure/amount (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| sla_target_pct | float | numeric (guess — verify) | (guess — verify) | - | 99.5; 99.5; 99.0; 99.5; 99.0 |
| contract_status | varchar | dimension (guess — verify) | (guess — verify) | - | ACTIVE; ENDED; ACTIVE; ACTIVE; ACTIVE |
| data_status | varchar | dimension (guess — verify) | (guess — verify) | - | SYNTHETIC_DEMO; SYNTHETIC_DEMO; SYNTHETIC_DEMO; SYNTHETIC_DE |

Example questions:
- How many rows are in ase.contracts?
- What is the date range of ase.contracts?
- Show top values for a categorical column in ase.contracts
- Sum of a numeric measure in ase.contracts (if any)
- List distinct dimension values from ase.contracts

### `dbo.GCC_Hackathon_contracts (1)`

- **Rows (approx):** 32
- **Columns:** 10
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: contract_id, client_id, service_line_id, contract_type, start_month, end_month, contract_value_inr, sla_target_pct, contract_status, data_status_

### `dbo.ubo_entities`

- **Rows (approx):** 32
- **Columns:** 10
- **PK:** ['entity_id']

_Structure only (not in deep-profile top 40). Columns: entity_id, entity_name, entity_type, jurisdiction, incorporation_date, registered_address, source_document_id, uploaded_at, project_id, blob_path_

### `dbo.ubo_ownership_relationships`

- **Rows (approx):** 32
- **Columns:** 11
- **PK:** ['relationship_id']

_Structure only (not in deep-profile top 40). Columns: relationship_id, parent_entity_id, child_entity_id, ownership_percentage, control_type, effective_date, verified, notes, uploaded_at, project_id, blob_path_

### `dbo.customers`

- **Purpose:** Business entity related to 'customers' (31 rows) (guess — verify)
- **One row:** One row ≈ one customer record (guess — verify)
- **Rows (approx):** 31
- **Columns:** 4
- **Date range (sample):** 2020-09-17 00:00:00 → 2024-11-25 00:00:00
- **PK:** ['customer_id']

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| customer_id | int | id/code (guess — verify) | (guess — verify) | - | 1; 2; 3; 4; 5 |
| customer_name | nvarchar | dimension (guess — verify) | (guess — verify) | ;PII:name | John Smith; Sarah Johnson; Michael Brown; Emily Davis; David |
| email | nvarchar | attribute (guess — verify) | (guess — verify) | ;PII:email | ****; ****; ****; ****; **** |
| join_date | date | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |

Example questions:
- How many rows are in dbo.customers?
- What is the date range of dbo.customers?
- Show top values for a categorical column in dbo.customers
- Sum of a numeric measure in dbo.customers (if any)
- List distinct dimension values from dbo.customers

### `FMCG_data.orders_info`

- **Rows (approx):** 31
- **Columns:** 15
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Order_ID, Product_ID, Buyer, Order_Date, Order_Quantity, Total_Amount, Order_Status, User_Rating, Unnamed: 8, Unnamed: 9, Unnamed: 10, Unnamed: 11, Unnamed: 12, Unnamed: 13, Unnamed: 14_

### `FMCG_data.Payment_info`

- **Rows (approx):** 31
- **Columns:** 6
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Order_ID, Payment_Date, Payment_Mode, Payment_Status, Transction_Id, Unnamed: 5_

### `dbo.flights`

- **Rows (approx):** 29
- **Columns:** 11
- **PK:** ['id']

_Structure only (not in deep-profile top 40). Columns: id, flight_number, airline, origin, destination, flight_date, departure_time, arrival_time, price_inr, status, available_seats_

### `mars.Monthly_Sales_Summary`

- **Rows (approx):** 27
- **Columns:** 15
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: CHOCOLATE & CONFECTIONERY — MONTHLY SALES REPORT  |  Q1 2026 (JAN – MAR), Unnamed: 1, Unnamed: 2, Unnamed: 3, Unnamed: 4, Unnamed: 5, Unnamed: 6, Unnamed: 7, Unnamed: 8, Unnamed: 9, Unnamed: 10, Unnamed: 11, Unnamed: 12, Unnamed: 13, Unnamed: 14_

### `dbo.Attributes`

- **Purpose:** Business entity related to 'Attributes' (25 rows) (guess — verify)
- **One row:** One row ≈ one Attribute record (guess — verify)
- **Rows (approx):** 25
- **Columns:** 3
- **PK:** ['ProductID', 'AttributeKey']

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| ProductID | int | id/code (guess — verify) | (guess — verify) | - | 101; 102; 103; 104; 105 |
| AttributeKey | varchar | id/code (guess — verify) | (guess — verify) | - | Brand; Brand; Brand; Brand; Brand |
| AttributeValue | varchar | measure/amount (guess — verify) | (guess — verify) | - | Dell; Samsung; Apple; Garmin; Sony |

Example questions:
- How many rows are in dbo.Attributes?
- What is the date range of dbo.Attributes?
- Show top values for a categorical column in dbo.Attributes
- Sum of a numeric measure in dbo.Attributes (if any)
- List distinct dimension values from dbo.Attributes

### `dbo.Customer`

- **Purpose:** Business entity related to 'Customer' (25 rows) (guess — verify)
- **One row:** One row ≈ one Customer record (guess — verify)
- **Rows (approx):** 25
- **Columns:** 6
- **PK:** ['CustomerID']

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| CustomerID | int | id/code (guess — verify) | (guess — verify) | - | 1; 2; 3; 4; 5 |
| FirstName | varchar | dimension (guess — verify) | (guess — verify) | - | Alice; Bob; Charlie; David; Eve |
| LastName | varchar | dimension (guess — verify) | (guess — verify) | - | Smith; Johnson; Williams; Brown; Davis |
| City | varchar | attribute (guess — verify) | (guess — verify) | - | New York; Los Angeles; Chicago; Houston; Phoenix |
| State | varchar | attribute (guess — verify) | (guess — verify) | - | NY; CA; IL; TX; AZ |
| Zip | varchar | attribute (guess — verify) | (guess — verify) | - | 10001; 90001; 60601; 77001; 85001 |

Example questions:
- How many rows are in dbo.Customer?
- What is the date range of dbo.Customer?
- Show top values for a categorical column in dbo.Customer
- Sum of a numeric measure in dbo.Customer (if any)
- List distinct dimension values from dbo.Customer

### `dbo.hospital_data_analysis`

- **Rows (approx):** 25
- **Columns:** 9
- **PK:** ['patient_id']

_Structure only (not in deep-profile top 40). Columns: patient_id, patient_name, discharge_date, primary_diagnosis, medications, diet, follow_up, warnings, discharge_instructions_

### `dbo.Product`

- **Purpose:** Business entity related to 'Product' (25 rows) (guess — verify)
- **One row:** One row ≈ one Product record (guess — verify)
- **Rows (approx):** 25
- **Columns:** 4
- **PK:** ['ProductID']

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| ProductID | int | id/code (guess — verify) | (guess — verify) | - | 101; 102; 103; 104; 105 |
| ProductName | varchar | dimension (guess — verify) | (guess — verify) | - | Laptop; Smartphone; Tablet; Smartwatch; Headphones |
| RecommendedPrice | decimal | measure/amount (guess — verify) | (guess — verify) | - | 1000.00; 700.00; 500.00; 300.00; 150.00 |
| Category | varchar | dimension (guess — verify) | (guess — verify) | - | Electronics; Electronics; Electronics; Wearable; Audio |

Example questions:
- How many rows are in dbo.Product?
- What is the date range of dbo.Product?
- Show top values for a categorical column in dbo.Product
- Sum of a numeric measure in dbo.Product (if any)
- List distinct dimension values from dbo.Product

### `dbo.Purchase`

- **Purpose:** Business entity related to 'Purchase' (25 rows) (guess — verify)
- **One row:** One row ≈ one Purchase record (guess — verify)
- **Rows (approx):** 25
- **Columns:** 5
- **Date range (sample):** 2016-01-02 00:00:00 → 2016-12-25 00:00:00
- **PK:** ['PurchaseID']

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| PurchaseID | int | id/code (guess — verify) | (guess — verify) | - | 1001; 1002; 1003; 1004; 1005 |
| ProductID | int | id/code (guess — verify) | (guess — verify) | - | 101; 102; 103; 104; 105 |
| CustomerID | int | id/code (guess — verify) | (guess — verify) | - | 1; 2; 3; 4; 5 |
| PurchasePrice | decimal | measure/amount (guess — verify) | (guess — verify) | - | 950.00; 680.00; 480.00; 290.00; 140.00 |
| PurchaseDate | date | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |

Example questions:
- How many rows are in dbo.Purchase?
- What is the date range of dbo.Purchase?
- Show top values for a categorical column in dbo.Purchase
- Sum of a numeric measure in dbo.Purchase (if any)
- List distinct dimension values from dbo.Purchase

### `dbo.GCC hackathon market signals`

- **Rows (approx):** 24
- **Columns:** 6
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: month, market_demand_index, industry_growth_pct, competitor_price_index, labor_cost_inflation_pct, customer_sentiment_index_

### `dbo.HRs3`

- **Rows (approx):** 23
- **Columns:** 6
- **PK:** ['ID']

_Structure only (not in deep-profile top 40). Columns: ID, PDF_Name, DocumentId, Content, Embedding, VectorBinary_

### `dbo.HRs5`

- **Rows (approx):** 23
- **Columns:** 6
- **PK:** ['ID']

_Structure only (not in deep-profile top 40). Columns: ID, PDF_Name, DocumentId, Content, Embedding, VectorBinary_

### `dbo.AMH_Data`

- **Rows (approx):** 21
- **Columns:** 24
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: property_id, property_address, tenant_name, source_pdf, document_id, document_type, received_date, sender, reference_number, summary, actionable, responsible_party, urgency, fine_amount, due_date, escalation_risk, recommended_action, confidence_score, llm_raw_output, review_status, reviewer, review_notes, reviewed_at, override_reason_

### `FMCG_data.invoice_info`

- **Rows (approx):** 21
- **Columns:** 7
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Invoice_ID, Order_ID, Invoice_Date, Amount_Due, Invoice_Status, Currency, Unnamed: 6_

### `FMCG_data.Product_info`

- **Rows (approx):** 21
- **Columns:** 7
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Product_ID, Supplier, Supplier_ID, Product_Name, Category, Price, Stock_Quantity_

### `FMCG_data.products_infor`

- **Rows (approx):** 21
- **Columns:** 7
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Product_ID, Supplier, Supplier_ID, Product_Name, Category, Price, Stock_Quantity_

### `FMCG_data.shipment_info`

- **Rows (approx):** 21
- **Columns:** 9
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Shipment_ID, Order_ID, Shipment_Date, Delivery_Date, Shipping_Status, Carrier, Shipment_Mode, Estimated_Delivery_Days, Warehouse_

### `bing.Copilot_User_Data`

- **Rows (approx):** 20
- **Columns:** 8
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: CodexConversationId, CodexBotRequestId, Date, QueryPhrase, ICE_L1, MUID, MBDate, ImpressionCnt_

### `dbo.ubo_registry`

- **Rows (approx):** 20
- **Columns:** 13
- **PK:** ['ubo_id']

_Structure only (not in deep-profile top 40). Columns: ubo_id, full_name, nationality, date_of_birth, passport_number, ownership_percentage, control_type, identification_status, linked_entities, source_document_id, uploaded_at, project_id, blob_path_

### `dupoint_email_data.Customer_info`

- **Rows (approx):** 20
- **Columns:** 2
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Order_ID, Customer_ID_

### `dupoint_email_data.Invoices`

- **Rows (approx):** 20
- **Columns:** 7
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Invoice_ID, Order_ID, Invoice_Date, Amount_Due, Invoice_Status, Currency, Exchange_Rate_

### `dupoint_email_data.Orders`

- **Rows (approx):** 20
- **Columns:** 9
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Order_ID, Product_Name, Category, Order_Date, Quantity, Total_Amount, User_Rating, Stock_Quantity, Warranty (Months)_

### `dupoint_email_data.Payments`

- **Rows (approx):** 20
- **Columns:** 6
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Order_ID, Payment_Date, Payment_Mode, Payment_Status, Refund_Status, Refund_Amount_

### `dupoint_email_data.Shipments`

- **Rows (approx):** 20
- **Columns:** 7
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Order_ID, Order_Date, Shipment_Date, Delivery_Status, Carrier, Shipment_Mode, Estimated_Delivery_Days_

### `Intellitag_data.Distributor_Products`

- **Rows (approx):** 20
- **Columns:** 9
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Distributor_Product_ID, Distributor_ID, Product_ID, Product_Name, Category, Price, Currency, Available_Stock, Delivery_Lead_Time_

### `Intellitag_data.Invoices`

- **Rows (approx):** 20
- **Columns:** 6
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Invoice_ID, Order_ID, Invoice_Date, Amount_Due, Invoice_Status, Currency_

### `Intellitag_data.Orders`

- **Rows (approx):** 20
- **Columns:** 10
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Order_ID, Product_Name, Category, Order_Date, Price/Unit, Quantity, Total_Amount, User_Rating, Stock_Quantity, Warranty (Months)_

### `Intellitag_data.Payments`

- **Rows (approx):** 20
- **Columns:** 7
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Order_ID, Payment_Date, Payment_Mode, Payment_Status, Refund_Status, Refund_Amount, Total Invoice Amount_

### `Intellitag_data.Shipments`

- **Rows (approx):** 20
- **Columns:** 7
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Order_ID, Order_Date, Shipment_Date, Delivery_Status, Carrier, Shipment_Mode, Estimated_Delivery_Days_

### `Updated_email_dupoint.Customer_info`

- **Rows (approx):** 20
- **Columns:** 2
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Order_ID, Customer_ID_

### `Updated_email_dupoint.Invoices`

- **Rows (approx):** 20
- **Columns:** 7
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Invoice_ID, Order_ID, Invoice_Date, Amount_Due, Invoice_Status, Currency, Exchange_Rate_

### `Updated_email_dupoint.Orders`

- **Rows (approx):** 20
- **Columns:** 9
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Order_ID, Product_Name, Category, Order_Date, Quantity, Total_Amount, User_Rating, Stock_Quantity, Warranty (Months)_

### `Updated_email_dupoint.Payments`

- **Rows (approx):** 20
- **Columns:** 6
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Order_ID, Payment_Date, Payment_Mode, Payment_Status, Refund_Status, Refund_Amount_

### `Updated_email_dupoint.Shipments`

- **Rows (approx):** 20
- **Columns:** 7
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Order_ID, Order_Date, Shipment_Date, Delivery_Status, Carrier, Shipment_Mode, Estimated_Delivery_Days_

### `mars.Urban_Grocery_KPI_Dashboard`

- **Rows (approx):** 19
- **Columns:** 17
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: URBAN_GROCERY  —  INVENTORY & SUPPLY CHAIN KPI DASHBOARD, Unnamed: 1, Unnamed: 2, Unnamed: 3, Unnamed: 4, Unnamed: 5, Unnamed: 6, Unnamed: 7, Unnamed: 8, Unnamed: 9, Unnamed: 10, Unnamed: 11, Unnamed: 12, Unnamed: 13, Unnamed: 14, Unnamed: 15, Unnamed: 16_

### `di.project_state`

- **Rows (approx):** 18
- **Columns:** 6
- **PK:** ['project_id']

_Structure only (not in deep-profile top 40). Columns: project_id, display_name, status, planned_end, actual_end, updated_at_

### `Intellitag_data.Customer_stock`

- **Rows (approx):** 18
- **Columns:** 3
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Product Name, Category, Quantity Left_

### `dbo.schema_metadata`

- **Rows (approx):** 17
- **Columns:** 5
- **PK:** ['id']

_Structure only (not in deep-profile top 40). Columns: id, table_name, column_name, data_type, description_

### `dupoint_email_data.Customer_stock`

- **Rows (approx):** 17
- **Columns:** 3
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Product Name, Category, Quantity Left_

### `dbo.first`

- **Rows (approx):** 16
- **Columns:** 14
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: SOFT DRINKS — MONTHLY SALES REPORT  |  JAN – MAR 2026, Unnamed: 1, Unnamed: 2, Unnamed: 3, Unnamed: 4, Unnamed: 5, Unnamed: 6, Unnamed: 7, Unnamed: 8, Unnamed: 9, Unnamed: 10, Unnamed: 11, Unnamed: 12, Unnamed: 13_

### `dbo.GCC_Hackathon_strategic_options`

- **Rows (approx):** 14
- **Columns:** 18
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: option_id, option_type, option_name, description, service_line_id, department_name, divisible_flag, min_funding_inr, max_funding_inr, upfront_cost_inr, annual_run_cost_change_inr, max_annual_uplift_inr, saturation_spend_inr, ramp_up_months, fte_change, execution_risk_score, talent_risk_score, data_status_

### `mars.Brand_Summary`

- **Rows (approx):** 14
- **Columns:** 9
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: BRAND-LEVEL SALES SUMMARY  |  Q1 2026, Unnamed: 1, Unnamed: 2, Unnamed: 3, Unnamed: 4, Unnamed: 5, Unnamed: 6, Unnamed: 7, Unnamed: 8_

### `dbo.Unified_Eval`

- **Rows (approx):** 13
- **Columns:** 33
- **PK:** ['Evaluation_id']

_Structure only (not in deep-profile top 40). Columns: Evaluation_id, Created_at, User_question, Analysis_type, SQL_answer, LLM_answer, Final_answer, RAI_check_passed, RAI_Score, RAI_Severity, RAI_blocked_reason, Helpfulness, Relevance, Level_of_Detail, Groundedness, Completeness, Faithfulness, Output_safety_score, PII_leak, Toxic_output, Output_governance_score, Restricted_data_exposed, output_compliance_score, Policy_violation, Composite_score, Status, Confidence, JEV_S1_toxic_prob, JEV_S1_pii_prob, JEV_S1_injection_prob…_

### `ase.clients`

- **Purpose:** Business entity related to 'clients' (12 rows) (guess — verify)
- **One row:** One row ≈ one client record (guess — verify)
- **Rows (approx):** 12
- **Columns:** 8
- **PK:** ['client_id']

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| client_id | varchar | id/code (guess — verify) | (guess — verify) | - | CL01; CL02; CL03; CL04; CL05 |
| client_name | varchar | dimension (guess — verify) | (guess — verify) | - | Vantara Financial Group; Meridian Health Systems; Orbis Reta |
| industry | varchar | attribute (guess — verify) | (guess — verify) | - | Banking & Financial Services; Healthcare; Retail & E-commerc |
| client_tier | varchar | attribute (guess — verify) | (guess — verify) | - | STRATEGIC; KEY; KEY; KEY; KEY |
| region | varchar | dimension (guess — verify) | (guess — verify) | - | India; North America; Europe; Middle East; India |
| client_since_month | varchar | attribute (guess — verify) | (guess — verify) | - | 2022-04; 2023-02; 2023-09; 2024-01; 2023-06 |
| revenue_share_target_pct | bigint | measure/amount (guess — verify) | (guess — verify) | - | 30; 14; 11; 9; 8 |
| data_status | varchar | dimension (guess — verify) | (guess — verify) | - | SYNTHETIC_DEMO; SYNTHETIC_DEMO; SYNTHETIC_DEMO; SYNTHETIC_DE |

Example questions:
- How many rows are in ase.clients?
- What is the date range of ase.clients?
- Show top values for a categorical column in ase.clients
- Sum of a numeric measure in ase.clients (if any)
- List distinct dimension values from ase.clients

### `dbo.GCC_Hackathon_clients`

- **Rows (approx):** 12
- **Columns:** 8
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: client_id, client_name, industry, client_tier, region, client_since_month, revenue_share_target_pct, data_status_

### `ase.assumptions`

- **Rows (approx):** 11
- **Columns:** 11
- **PK:** ['assumption_id']

_Structure only (not in deep-profile top 40). Columns: assumption_id, category, assumption_name, value_min, value_likely, value_max, unit, applies_to, description, assumption_basis, data_status_

### `dbo.GCC_Hackathon_assumptions (1)`

- **Rows (approx):** 11
- **Columns:** 11
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: assumption_id, category, assumption_name, value_min, value_likely, value_max, unit, applies_to, description, assumption_basis, data_status_

### `dupoint_email_data.Distributor_Products`

- **Rows (approx):** 10
- **Columns:** 9
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Distributor_Product_ID, Distributor_ID, Product_ID, Product_Name, Category, Price, Currency, Available_Stock, Delivery_Lead_Time_

### `Intellitag_data.Distributor_Orders`

- **Rows (approx):** 10
- **Columns:** 6
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Distributor_Order_ID, Distributor_ID, Order_Date, Order_Status, Total_Amount, Currency_

### `Intellitag_data.Product_Pricing_History`

- **Rows (approx):** 10
- **Columns:** 6
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Price_History_ID, Distributor_ID, Product_ID, Previous_Price, New_Price, Change_Date_

### `Intellitag_data.Products`

- **Rows (approx):** 10
- **Columns:** 5
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Product_ID, Product_Name, Category, Price, Stock_Quantity_

### `Intellitag_data.Shipment_Tracking`

- **Rows (approx):** 10
- **Columns:** 6
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Shipment_ID, Distributor_Order_ID, Shipment_Date, Delivery_Status, Carrier, Estimated_Delivery_Date_

### `dbo.products`

- **Purpose:** Business entity related to 'products' (8 rows) (guess — verify)
- **One row:** One row ≈ one product record (guess — verify)
- **Rows (approx):** 8
- **Columns:** 4
- **PK:** ['product_id']

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| product_id | int | id/code (guess — verify) | (guess — verify) | - | 1; 2; 3; 4; 5 |
| product_name | nvarchar | dimension (guess — verify) | (guess — verify) | - | Laptop; Mouse; Keyboard; Monitor; Headphones |
| category | nvarchar | dimension (guess — verify) | (guess — verify) | - | Electronics; Accessories; Accessories; Electronics; Accessor |
| price | decimal | measure/amount (guess — verify) | (guess — verify) | - | 999.99; 29.99; 79.99; 299.99; 149.99 |

Example questions:
- How many rows are in dbo.products?
- What is the date range of dbo.products?
- Show top values for a categorical column in dbo.products
- Sum of a numeric measure in dbo.products (if any)
- List distinct dimension values from dbo.products

### `ase.service_lines`

- **Purpose:** Business entity related to 'service_lines' (7 rows) (guess — verify)
- **One row:** One row ≈ one service_line record (guess — verify)
- **Rows (approx):** 7
- **Columns:** 7
- **PK:** ['service_line_id']

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| service_line_id | varchar | id/code (guess — verify) | (guess — verify) | - | SL01; SL02; SL03; SL04; SL05 |
| service_line_name | varchar | dimension (guess — verify) | (guess — verify) | - | AI Engineering Services; Generative AI & Agent Solutions; Da |
| department_name | varchar | dimension (guess — verify) | (guess — verify) | - | AI Engineering; AI Engineering; Data Engineering; Data Scien |
| service_status | varchar | dimension (guess — verify) | (guess — verify) | - | CORE; EMERGING; CORE; CORE; CORE |
| department_revenue_share_pct | bigint | measure/amount (guess — verify) | (guess — verify) | - | 65; 35; 100; 100; 88 |
| description | varchar | dimension (guess — verify) | (guess — verify) | - | Custom AI/ML solution engineering and model integration for  |
| data_status | varchar | dimension (guess — verify) | (guess — verify) | - | SYNTHETIC_DEMO; SYNTHETIC_DEMO; SYNTHETIC_DEMO; SYNTHETIC_DE |

Example questions:
- How many rows are in ase.service_lines?
- What is the date range of ase.service_lines?
- Show top values for a categorical column in ase.service_lines
- Sum of a numeric measure in ase.service_lines (if any)
- List distinct dimension values from ase.service_lines

### `dbo.GCC_Hackathon_service_lines`

- **Rows (approx):** 7
- **Columns:** 7
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: service_line_id, service_line_name, department_name, service_status, department_revenue_share_pct, description, data_status_

### `di.expenses`

- **Purpose:** Business entity related to 'expenses' (7 rows) (guess — verify)
- **One row:** One row ≈ one expense record (guess — verify)
- **Rows (approx):** 7
- **Columns:** 9
- **Date range (sample):** 2026-11-11 00:00:00 → 2026-11-16 05:39:15.377173
- **PK:** ['id']

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| id | bigint | id/code (guess — verify) | (guess — verify) | - | 3; 4; 5; 6; 8 |
| project_id | nvarchar | id/code (guess — verify) | (guess — verify) | - | P002; P002; P002; P002; P002 |
| department | nvarchar | attribute (guess — verify) | (guess — verify) | - | Data Engineering; Data Engineering; Data Engineering; Data E |
| category | nvarchar | dimension (guess — verify) | (guess — verify) | - | recruitment; recruitment; recruitment; recruitment; tools-li |
| amount | decimal | measure/amount (guess — verify) | (guess — verify) | - | 12000.50; 55.25; 77.50; 100.50; 10.00 |
| entry_date | date | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| description | nvarchar | dimension (guess — verify) | (guess — verify) | - |  |
| event_id | bigint | id/code (guess — verify) | (guess — verify) | - | 26; 28; 29; 30; 66 |
| created_at | datetime2 | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |

Example questions:
- How many rows are in di.expenses?
- What is the date range of di.expenses?
- Show top values for a categorical column in di.expenses
- Sum of a numeric measure in di.expenses (if any)
- List distinct dimension values from di.expenses

### `retail.Category`

- **Rows (approx):** 7
- **Columns:** 2
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: category_id, category_name_

### `dbo.department_info`

- **Rows (approx):** 6
- **Columns:** 8
- **PK:** ['Department_ID']

_Structure only (not in deep-profile top 40). Columns: Department_ID, Manager_Name, Department_Start_Date, Number_of_Years_Present, Department_Name, Manager_ID, Location, Department_Budget_

### `di.overtime_entries`

- **Purpose:** Business entity related to 'overtime_entries' (6 rows) (guess — verify)
- **One row:** One row ≈ one overtime_entrie record (guess — verify)
- **Rows (approx):** 6
- **Columns:** 9
- **Date range (sample):** 2026-11-11 00:00:00 → 2026-11-13 09:12:27.977585
- **PK:** ['id']

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| id | bigint | id/code (guess — verify) | (guess — verify) | - | 4; 5; 6; 7; 8 |
| department | nvarchar | attribute (guess — verify) | (guess — verify) | - | Data Engineering; Data Engineering; Data Engineering; Data E |
| project_id | nvarchar | id/code (guess — verify) | (guess — verify) | - | P032; P032 |
| hours | decimal | numeric (guess — verify) | (guess — verify) | - | 18.00; 7.50; 1.25; 2.50; 4.00 |
| reason | nvarchar | attribute (guess — verify) | (guess — verify) | - | understaffing; incident; delivery-deadline; delivery-deadlin |
| entry_date | date | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |
| note | nvarchar | attribute (guess — verify) | (guess — verify) | - |  |
| event_id | bigint | id/code (guess — verify) | (guess — verify) | - | 33; 34; 35; 36; 65 |
| created_at | datetime2 | date (guess — verify) | (guess — verify) | - | ****; ****; ****; ****; **** |

Example questions:
- How many rows are in di.overtime_entries?
- What is the date range of di.overtime_entries?
- Show top values for a categorical column in di.overtime_entries
- Sum of a numeric measure in di.overtime_entries (if any)
- List distinct dimension values from di.overtime_entries

### `dupoint_email_data.Distributor_Orders`

- **Rows (approx):** 5
- **Columns:** 6
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Distributor_Order_ID, Distributor_ID, Order_Date, Order_Status, Total_Amount, Currency_

### `dupoint_email_data.Distributors`

- **Rows (approx):** 5
- **Columns:** 8
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Distributor_ID, Distributor_Name, Contact_Person, Email, Phone, Location, Rating, Status_

### `dupoint_email_data.Product_Pricing_History`

- **Rows (approx):** 5
- **Columns:** 6
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Price_History_ID, Distributor_ID, Product_ID, Previous_Price, New_Price, Change_Date_

### `dupoint_email_data.Products`

- **Rows (approx):** 5
- **Columns:** 5
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Product_ID, Product_Name, Category, Price, Stock_Quantity_

### `dupoint_email_data.Shipment_Tracking`

- **Rows (approx):** 5
- **Columns:** 6
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Shipment_ID, Distributor_Order_ID, Shipment_Date, Delivery_Status, Carrier, Estimated_Delivery_Date_

### `Email_Automation.Distributor_Orders`

- **Rows (approx):** 5
- **Columns:** 6
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Distributor_Order_ID, Distributor_ID, Order_Date, Order_Status, Total_Amount, Currency_

### `Email_Automation.Distributors`

- **Rows (approx):** 5
- **Columns:** 8
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Distributor_ID, Distributor_Name, Contact_Person, Email, Phone, Location, Rating, Status_

### `Intellitag_data.Distributors`

- **Rows (approx):** 5
- **Columns:** 8
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Distributor_ID, Distributor_Name, Contact_Person, Email, Phone, Location, Rating, Status_

### `Updated_email_dupoint.Products`

- **Rows (approx):** 5
- **Columns:** 5
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: Product_ID, Product_Name, Category, Price, Stock_Quantity_

### `di.new_projects`

- **Purpose:** Business entity related to 'new_projects' (4 rows) (guess — verify)
- **One row:** One row ≈ one new_project record (guess — verify)
- **Rows (approx):** 4
- **Columns:** 10
- **Date range (sample):** 2026-11-12 05:49:58.190565 → 2027-03-31 00:00:00
- **PK:** ['project_id']

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| project_id | nvarchar | id/code (guess — verify) | (guess — verify) | - | P247; P249; P250; P251 |
| name | nvarchar | dimension (guess — verify) | (guess — verify) | - | U****; U****; U****; G**** |
| department | nvarchar | attribute (guess — verify) | (guess — verify) | - | Data Engineering; Data Engineering; Data Engineering; AI Eng |
| month | nvarchar | attribute (guess — verify) | (guess — verify) | - | 2026-11; 2026-11; 2026-11; 2026-11 |
| priority | nvarchar | attribute (guess — verify) | (guess — verify) | - | Medium; Medium; Medium; High |
| planned_effort_days | int | numeric (guess — verify) | (guess — verify) | - | 120; 100; 90; 120 |
| estimated_revenue_impact | bigint | measure/amount (guess — verify) | (guess — verify) | - | 500000.0; 500000.0 |
| planned_end | date | date (guess — verify) | (guess — verify) | - | ****; ****; ****; **** |
| event_id | bigint | id/code (guess — verify) | (guess — verify) | - | 52; 54; 55; 68 |
| created_at | datetime2 | date (guess — verify) | (guess — verify) | - | ****; ****; ****; **** |

Example questions:
- How many rows are in di.new_projects?
- What is the date range of di.new_projects?
- Show top values for a categorical column in di.new_projects
- Sum of a numeric measure in di.new_projects (if any)
- List distinct dimension values from di.new_projects

### `di.sla_incidents`

- **Purpose:** Business entity related to 'sla_incidents' (4 rows) (guess — verify)
- **One row:** One row ≈ one sla_incident record (guess — verify)
- **Rows (approx):** 4
- **Columns:** 9
- **Date range (sample):** 2026-11-11 00:00:00 → 2026-11-13 09:13:09.723119
- **PK:** ['id']

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| id | bigint | id/code (guess — verify) | (guess — verify) | - | 3; 4; 6; 7 |
| project_id | nvarchar | id/code (guess — verify) | (guess — verify) | - | P002; P002; P002; P002 |
| department | nvarchar | attribute (guess — verify) | (guess — verify) | - | Data Engineering; Data Engineering; Data Engineering; Data E |
| observed_sla | decimal | numeric (guess — verify) | (guess — verify) | - | 82.50; 91.00; 85.00; 85.00 |
| severity | nvarchar | attribute (guess — verify) | (guess — verify) | - | major; minor; major; major |
| entry_date | date | date (guess — verify) | (guess — verify) | - | ****; ****; ****; **** |
| description | nvarchar | dimension (guess — verify) | (guess — verify) | - | live test |
| event_id | bigint | id/code (guess — verify) | (guess — verify) | - | 31; 32; 67; 72 |
| created_at | datetime2 | date (guess — verify) | (guess — verify) | - | ****; ****; ****; **** |

Example questions:
- How many rows are in di.sla_incidents?
- What is the date range of di.sla_incidents?
- Show top values for a categorical column in di.sla_incidents
- Sum of a numeric measure in di.sla_incidents (if any)
- List distinct dimension values from di.sla_incidents

### `retail.supplier_procurement`

- **Rows (approx):** 4
- **Columns:** 3
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: SupplierID, SupplierName, BuyerNAME_

### `dbo.Eval_Solutions`

- **Purpose:** Business entity related to 'Eval_Solutions' (3 rows) (guess — verify)
- **One row:** One row ≈ one Eval_Solution record (guess — verify)
- **Rows (approx):** 3
- **Columns:** 7
- **Date range (sample):** 2026-06-24 03:10:56.488098 → 2026-06-26 11:03:12.165292
- **PK:** ['solution_id']

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| solution_id | varchar | id/code (guess — verify) | (guess — verify) | - | sol_001; sol_002; sol_003 |
| name | nvarchar | dimension (guess — verify) | (guess — verify) | - | U****; U****; U**** |
| owner | nvarchar | attribute (guess — verify) | (guess — verify) | - | Affine Analytics; Affine Analytics; Affine Analytics |
| solution_type | varchar | dimension (guess — verify) | (guess — verify) | - | RAG Chat; RAG Chat; RAG Chat |
| environment | varchar | attribute (guess — verify) | (guess — verify) | - | Production; Production; Production |
| description | nvarchar | dimension (guess — verify) | (guess — verify) | - |  |
| created_at | datetime2 | date (guess — verify) | (guess — verify) | - | ****; ****; **** |

Example questions:
- How many rows are in dbo.Eval_Solutions?
- What is the date range of dbo.Eval_Solutions?
- Show top values for a categorical column in dbo.Eval_Solutions
- Sum of a numeric measure in dbo.Eval_Solutions (if any)
- List distinct dimension values from dbo.Eval_Solutions

### `di.employee_exits`

- **Purpose:** Business entity related to 'employee_exits' (3 rows) (guess — verify)
- **One row:** One row ≈ one employee_exit record (guess — verify)
- **Rows (approx):** 3
- **Columns:** 5
- **Date range (sample):** 2026-11-12 06:03:53.412492 → 2026-12-01 00:00:00
- **PK:** ['employee_id']

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| employee_id | nvarchar | id/code (guess — verify) | (guess — verify) | - | E006; E018; E106 |
| last_working_day | date | date (guess — verify) | (guess — verify) | - | ****; ****; **** |
| reason | nvarchar | attribute (guess — verify) | (guess — verify) | - | better-opportunity; personal; personal |
| event_id | bigint | id/code (guess — verify) | (guess — verify) | - | 70; 64; 57 |
| created_at | datetime2 | date (guess — verify) | (guess — verify) | - | ****; ****; **** |

Example questions:
- How many rows are in di.employee_exits?
- What is the date range of di.employee_exits?
- Show top values for a categorical column in di.employee_exits
- Sum of a numeric measure in di.employee_exits (if any)
- List distinct dimension values from di.employee_exits

### `di.new_employees`

- **Purpose:** Business entity related to 'new_employees' (3 rows) (guess — verify)
- **One row:** One row ≈ one new_employee record (guess — verify)
- **Rows (approx):** 3
- **Columns:** 8
- **Date range (sample):** 2026-11-12 00:00:00 → 2026-11-12 06:08:25.286316
- **PK:** ['employee_id']

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| employee_id | nvarchar | id/code (guess — verify) | (guess — verify) | - | E106; E107; E108 |
| employee_name | nvarchar | dimension (guess — verify) | (guess — verify) | - | UI Test Hire; UI Test Hire B; UI Test Hire C |
| department | nvarchar | attribute (guess — verify) | (guess — verify) | - | Data Engineering; Data Engineering; Data Engineering |
| role | nvarchar | attribute (guess — verify) | (guess — verify) | - | Engineer; Engineer; Engineer |
| hire_date | date | date (guess — verify) | (guess — verify) | - | ****; ****; **** |
| salary | bigint | numeric (guess — verify) | (guess — verify) | - | 1000000; 1000000; 1000000 |
| event_id | bigint | id/code (guess — verify) | (guess — verify) | - | 56; 58; 59 |
| created_at | datetime2 | date (guess — verify) | (guess — verify) | - | ****; ****; **** |

Example questions:
- How many rows are in di.new_employees?
- What is the date range of di.new_employees?
- Show top values for a categorical column in di.new_employees
- Sum of a numeric measure in di.new_employees (if any)
- List distinct dimension values from di.new_employees

### `di.project_demand`

- **Purpose:** Business entity related to 'project_demand' (3 rows) (guess — verify)
- **One row:** One row ≈ one project_demand record (guess — verify)
- **Rows (approx):** 3
- **Columns:** 5
- **PK:** ['id']

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| id | bigint | id/code (guess — verify) | (guess — verify) | - | 5; 6; 7 |
| project_id | nvarchar | id/code (guess — verify) | (guess — verify) | - | P247; P247; P251 |
| role | nvarchar | attribute (guess — verify) | (guess — verify) | - | Engineer; Lead; Analyst |
| headcount | int | measure/quantity (guess — verify) | (guess — verify) | - | 2; 1; 2 |
| allocation_pct | int | numeric (guess — verify) | (guess — verify) | - | 100; 50; 50 |

Example questions:
- How many rows are in di.project_demand?
- What is the date range of di.project_demand?
- Show top values for a categorical column in di.project_demand
- Sum of a numeric measure in di.project_demand (if any)
- List distinct dimension values from di.project_demand

### `di.revenue_entries`

- **Purpose:** Business entity related to 'revenue_entries' (1 rows) (guess — verify)
- **One row:** One row ≈ one revenue_entrie record (guess — verify)
- **Rows (approx):** 1
- **Columns:** 9
- **Date range (sample):** 2026-11-11 00:00:00 → 2026-11-11 12:04:32.595243
- **PK:** ['id']

| name | type | meaning | unit | flags | example values |
|------|------|---------|------|-------|----------------|
| id | bigint | id/code (guess — verify) | (guess — verify) | - | 2 |
| project_id | nvarchar | id/code (guess — verify) | (guess — verify) | - | P002 |
| department | nvarchar | attribute (guess — verify) | (guess — verify) | - | Data Engineering |
| kind | nvarchar | attribute (guess — verify) | (guess — verify) | - | milestone |
| amount | decimal | measure/amount (guess — verify) | (guess — verify) | - | 40000.00 |
| entry_date | date | date (guess — verify) | (guess — verify) | - | **** |
| note | nvarchar | attribute (guess — verify) | (guess — verify) | - |  |
| event_id | bigint | id/code (guess — verify) | (guess — verify) | - | 27 |
| created_at | datetime2 | date (guess — verify) | (guess — verify) | - | **** |

Example questions:
- How many rows are in di.revenue_entries?
- What is the date range of di.revenue_entries?
- Show top values for a categorical column in di.revenue_entries
- Sum of a numeric measure in di.revenue_entries (if any)
- List distinct dimension values from di.revenue_entries

### `dbo.bing.Copilot_User_Data`

- **Rows (approx):** 0
- **Columns:** 8
- **PK:** ['CodexConversationId']

_Structure only (not in deep-profile top 40). Columns: CodexConversationId, CodexBotRequestId, Date, QueryPhrase, ICE_L1, MUID, MBDate, ImpressionCnt_

### `dbo.bing.User_Activity_Log`

- **Rows (approx):** 0
- **Columns:** 6
- **PK:** ['UserId']

_Structure only (not in deep-profile top 40). Columns: UserId, SessionId, EventType, EventTime, ProductCategory, EventValue_

### `dbo.dupoint_email_data.Customer_info`

- **Rows (approx):** 0
- **Columns:** 2
- **PK:** ['Order_ID']

_Structure only (not in deep-profile top 40). Columns: Order_ID, Customer_ID_

### `dbo.dupoint_email_data.Customer_stock`

- **Rows (approx):** 0
- **Columns:** 3
- **PK:** ['Product Name']

_Structure only (not in deep-profile top 40). Columns: Product Name, Category, Quantity Left_

### `dbo.dupoint_email_data.Distributor_Orders`

- **Rows (approx):** 0
- **Columns:** 6
- **PK:** ['Distributor_Order_ID']

_Structure only (not in deep-profile top 40). Columns: Distributor_Order_ID, Distributor_ID, Order_Date, Order_Status, Total_Amount, Currency_

### `dbo.dupoint_email_data.Distributor_Products`

- **Rows (approx):** 0
- **Columns:** 9
- **PK:** ['Distributor_Product_ID']

_Structure only (not in deep-profile top 40). Columns: Distributor_Product_ID, Distributor_ID, Product_ID, Product_Name, Category, Price, Currency, Available_Stock, Delivery_Lead_Time_

### `dbo.dupoint_email_data.Distributors`

- **Rows (approx):** 0
- **Columns:** 8
- **PK:** ['Distributor_ID']

_Structure only (not in deep-profile top 40). Columns: Distributor_ID, Distributor_Name, Contact_Person, Email, Phone, Location, Rating, Status_

### `dbo.dupoint_email_data.Invoices`

- **Rows (approx):** 0
- **Columns:** 7
- **PK:** ['Invoice_ID']

_Structure only (not in deep-profile top 40). Columns: Invoice_ID, Order_ID, Invoice_Date, Amount_Due, Invoice_Status, Currency, Exchange_Rate_

### `dbo.dupoint_email_data.Orders`

- **Rows (approx):** 0
- **Columns:** 9
- **PK:** ['Order_ID']

_Structure only (not in deep-profile top 40). Columns: Order_ID, Product_Name, Category, Order_Date, Quantity, Total_Amount, User_Rating, Stock_Quantity, Warranty_

### `dbo.dupoint_email_data.Payments`

- **Rows (approx):** 0
- **Columns:** 6
- **PK:** ['Order_ID']

_Structure only (not in deep-profile top 40). Columns: Order_ID, Payment_Date, Payment_Mode, Payment_Status, Refund_Status, Refund_Amount_

### `dbo.dupoint_email_data.Product_Pricing_History`

- **Rows (approx):** 0
- **Columns:** 6
- **PK:** ['Price_History_ID']

_Structure only (not in deep-profile top 40). Columns: Price_History_ID, Distributor_ID, Product_ID, Previous_Price, New_Price, Change_Date_

### `dbo.dupoint_email_data.Products`

- **Rows (approx):** 0
- **Columns:** 5
- **PK:** ['Product_ID']

_Structure only (not in deep-profile top 40). Columns: Product_ID, Product_Name, Category, Price, Stock_Quantity_

### `dbo.dupoint_email_data.Shipment_Tracking`

- **Rows (approx):** 0
- **Columns:** 6
- **PK:** ['Shipment_ID']

_Structure only (not in deep-profile top 40). Columns: Shipment_ID, Distributor_Order_ID, Shipment_Date, Delivery_Status, Carrier, Estimated_Delivery_Date_

### `dbo.dupoint_email_data.Shipments`

- **Rows (approx):** 0
- **Columns:** 7
- **PK:** ['Order_ID']

_Structure only (not in deep-profile top 40). Columns: Order_ID, Order_Date, Shipment_Date, Delivery_Status, Carrier, Shipment_Mode, Estimated_Delivery_Days_

### `dbo.Email.promotional_table`

- **Rows (approx):** 0
- **Columns:** 8
- **PK:** ['id']

_Structure only (not in deep-profile top 40). Columns: id, sender_name, sender_email, received_time, summary, category, content, raw_content_

### `dbo.Email_Automation.Distributor_Orders`

- **Rows (approx):** 0
- **Columns:** 6
- **PK:** ['Distributor_Order_ID ']

_Structure only (not in deep-profile top 40). Columns: Distributor_Order_ID , Distributor_ID, Order_Date, Order_Status, Total_Amount, Currency_

### `dbo.Email_Automation.Distributors`

- **Rows (approx):** 0
- **Columns:** 8
- **PK:** ['Distributor_ID ']

_Structure only (not in deep-profile top 40). Columns: Distributor_ID , Distributor_Name, Contact_Person, Email, Phone, Location, Rating, Status_

### `dbo.FMCG_data.invoice_info`

- **Rows (approx):** 0
- **Columns:** 6
- **PK:** ['Invoice_ID']

_Structure only (not in deep-profile top 40). Columns: Invoice_ID, Order_ID, Invoice_Date, Amount_Due, Invoice_Status, Currency_

### `dbo.FMCG_data.orders_info`

- **Rows (approx):** 0
- **Columns:** 8
- **PK:** ['Order_ID']

_Structure only (not in deep-profile top 40). Columns: Order_ID, Product_ID, Buyer, Order_Date, Order_Quantity, Total_Amount, Order_Status, User_Rating_

### `dbo.FMCG_data.Payment_info`

- **Rows (approx):** 0
- **Columns:** 5
- **PK:** ['Order_ID']

_Structure only (not in deep-profile top 40). Columns: Order_ID, Payment_Date, Payment_Mode, Payment_Status, Transaction_Id_

### `dbo.FMCG_data.product_info`

- **Rows (approx):** 0
- **Columns:** 7
- **PK:** ['Product_ID']

_Structure only (not in deep-profile top 40). Columns: Product_ID, Supplier, Supplier_ID, Product_Name, Category, Price, Stock_Quantity_

### `dbo.FMCG_data.products_infor`

- **Rows (approx):** 0
- **Columns:** 7
- **PK:** ['Product_ID']

_Structure only (not in deep-profile top 40). Columns: Product_ID, Supplier, Supplier_ID, Product_Name, Category, Price, Stock_Quantity_

### `dbo.FMCG_data.shipment_info`

- **Rows (approx):** 0
- **Columns:** 9
- **PK:** ['Shipment_ID']

_Structure only (not in deep-profile top 40). Columns: Shipment_ID, Order_ID, Shipment_Date, Delivery_Date, Shipping_Status, Carrier, Shipment_Mode, Estimated_Delivery_Days, Warehouse_

### `dbo.Intellitag_data.Customer_stock`

- **Rows (approx):** 0
- **Columns:** 3
- **PK:** ['Product Name']

_Structure only (not in deep-profile top 40). Columns: Product Name, Category, Quantity Left_

### `dbo.Intellitag_data.Distributor_Orders`

- **Rows (approx):** 0
- **Columns:** 6
- **PK:** ['Distributor_Order_ID']

_Structure only (not in deep-profile top 40). Columns: Distributor_Order_ID, Distributor_ID, Order_Date, Order_Status, Total_Amount, Currency_

### `dbo.Intellitag_data.Distributor_Products`

- **Rows (approx):** 0
- **Columns:** 9
- **PK:** ['Distributor_Product_ID']

_Structure only (not in deep-profile top 40). Columns: Distributor_Product_ID, Distributor_ID, Product_ID, Product_Name, Category, Price, Currency, Available_Stock, Delivery_Lead_Time_

### `dbo.Intellitag_data.Distributors`

- **Rows (approx):** 0
- **Columns:** 8
- **PK:** ['Distributor_ID']

_Structure only (not in deep-profile top 40). Columns: Distributor_ID, Distributor_Name, Contact_Person, Email, Phone, Location, Rating, Status_

### `dbo.Intellitag_data.Invoices`

- **Rows (approx):** 0
- **Columns:** 6
- **PK:** ['Invoice_ID']

_Structure only (not in deep-profile top 40). Columns: Invoice_ID, Order_ID, Invoice_Date, Amount_Due, Invoice_Status, Currency_

### `dbo.Intellitag_data.mohit`

- **Rows (approx):** 0
- **Columns:** 6
- **PK:** ['Distributor_Order_ID']

_Structure only (not in deep-profile top 40). Columns: Distributor_Order_ID, Distributor_ID, Order_Date, Order_Status, Total_Amount, Currency_

### `dbo.Intellitag_data.Orders`

- **Rows (approx):** 0
- **Columns:** 10
- **PK:** ['Order_ID']

_Structure only (not in deep-profile top 40). Columns: Order_ID, Product_Name, Order_Date, Category, Price/Unit, Quantity, Total_Amount, User_Rating, Stock_Quantity, Warranty(Months)_

### `dbo.Intellitag_data.Payments`

- **Rows (approx):** 0
- **Columns:** 6
- **PK:** ['Order_ID']

_Structure only (not in deep-profile top 40). Columns: Order_ID, Payment_Date, Payment_Mode, Payment_Status, Refund_Status, Refund_Amount_

### `dbo.Intellitag_data.Product_Pricing_History`

- **Rows (approx):** 0
- **Columns:** 6
- **PK:** ['Price_History_ID']

_Structure only (not in deep-profile top 40). Columns: Price_History_ID, Distributor_ID, Product_ID, Previous_Price, New_Price, Change_Date_

### `dbo.Intellitag_data.Products`

- **Rows (approx):** 0
- **Columns:** 5
- **PK:** ['Product_ID']

_Structure only (not in deep-profile top 40). Columns: Product_ID, Product_Name, Category, Price, Stock_Quantity_

### `dbo.Intellitag_data.Shipment_Tracking`

- **Rows (approx):** 0
- **Columns:** 6
- **PK:** ['Shipment_ID']

_Structure only (not in deep-profile top 40). Columns: Shipment_ID, Distributor_Order_ID, Shipment_Date, Delivery_Status, Carrier, Estimated_Delivery_Date_

### `dbo.Intellitag_data.Shipments`

- **Rows (approx):** 0
- **Columns:** 7
- **PK:** ['Order_ID']

_Structure only (not in deep-profile top 40). Columns: Order_ID, Order_Date, Shipment_Date, Delivery_Status, Carrier, Shipment_Mode, Estimated_Delivery_Date_

### `dbo.ProductReviews`

- **Rows (approx):** 0
- **Columns:** 3
- **PK:** ['ReviewId']

_Structure only (not in deep-profile top 40). Columns: ReviewId, ReviewText, VectorValue_

### `dbo.retail.procurement_tables`

- **Rows (approx):** 0
- **Columns:** 5
- **PK:** ['Buyer']

_Structure only (not in deep-profile top 40). Columns: Buyer, InvoiceDate, DueDate, Amount, Status_

### `dbo.retail.supplier_procurement`

- **Rows (approx):** 0
- **Columns:** 3
- **PK:** ['SupplierID']

_Structure only (not in deep-profile top 40). Columns: SupplierID, SupplierName, BuyerNAME_

### `dbo.test_vector_support.FoodReviews`

- **Rows (approx):** 0
- **Columns:** 6
- **PK:** ['ID']

_Structure only (not in deep-profile top 40). Columns: ID, Score, Summary, Text, combined, vector_

### `dbo.test_vectorSupport.FoodReviews`

- **Rows (approx):** 0
- **Columns:** 6
- **PK:** ['ID']

_Structure only (not in deep-profile top 40). Columns: ID, Score, Summary, Text, combined, vector_

### `dbo.Unified_email.orders`

- **Rows (approx):** 0
- **Columns:** 10
- **PK:** ['Order_ID']

_Structure only (not in deep-profile top 40). Columns: Order_ID, Product_Name, Category, Order_Date, Quantity, Total_Amount, Stock_Availability, User_Rating, Stock_Quantity, Warranty _

### `dbo.Unified_email.payments`

- **Rows (approx):** 0
- **Columns:** 5
- **PK:** ['Order_ID']

_Structure only (not in deep-profile top 40). Columns: Order_ID, Payment_Mode, Payment_Status, Refund_Status, Refund_Amount_

### `dbo.Unified_email.shipment`

- **Rows (approx):** 0
- **Columns:** 6
- **PK:** ['Order_Date']

_Structure only (not in deep-profile top 40). Columns: Order_Date, Shipment_Date, Delivery_Status, Carrier, Shipment_Mode, Estimated_Delivery_Days_

### `dbo.Updated_email_dupoint.Customer_info`

- **Rows (approx):** 0
- **Columns:** 2
- **PK:** ['Order_ID']

_Structure only (not in deep-profile top 40). Columns: Order_ID, Customer_ID_

### `dbo.Updated_email_dupoint.Invoices`

- **Rows (approx):** 0
- **Columns:** 7
- **PK:** ['Invoice_ID']

_Structure only (not in deep-profile top 40). Columns: Invoice_ID, Order_ID, Invoice_Date, Amount_Due, Invoice_Status, Currency, Exchange_Rate_

### `dbo.Updated_email_dupoint.Orders`

- **Rows (approx):** 0
- **Columns:** 9
- **PK:** ['Order_ID']

_Structure only (not in deep-profile top 40). Columns: Order_ID, Product_Name, Category, Order_Date, Quantity, Total_Amount, User_Rating, Stock_Quantity, Warranty_

### `dbo.Updated_email_dupoint.Payments`

- **Rows (approx):** 0
- **Columns:** 6
- **PK:** ['Order_ID']

_Structure only (not in deep-profile top 40). Columns: Order_ID, Payment_Date, Payment_Mode, Payment_Status, Refund_Status, Refund_Amount_

### `dbo.Updated_email_dupoint.Products`

- **Rows (approx):** 0
- **Columns:** 5
- **PK:** ['Product_ID']

_Structure only (not in deep-profile top 40). Columns: Product_ID, Product_Name, Category, Price, Stock_Quantity_

### `dbo.Updated_email_dupoint.Shipments`

- **Rows (approx):** 0
- **Columns:** 7
- **PK:** ['Order_ID']

_Structure only (not in deep-profile top 40). Columns: Order_ID, Order_Date, Shipment_Date, Delivery_Status, Carrier, Shipment_Mode, Estimated_Delivery_Days_

### `dbo.wa_email_data.Customer_stock`

- **Rows (approx):** 0
- **Columns:** 4
- **PK:** ['Product Name']

_Structure only (not in deep-profile top 40). Columns: Product Name, Category, Quantity Left, Customer_ID_

### `di.department_autonomy`

- **Rows (approx):** 0
- **Columns:** 5
- **PK:** ['department']

_Structure only (not in deep-profile top 40). Columns: department, level, max_risk, min_confidence, updated_at_

### `Email.promotional_table`

- **Rows (approx):** 0
- **Columns:** 8
- **PK:** ['id']

_Structure only (not in deep-profile top 40). Columns: id, sender_name, sender_email, received_time, summary, category, content, raw_content_

### `Updated_email_dupoint.PowerBI_Audit`

- **Rows (approx):** 0
- **Columns:** 16
- **PK:** (none detected)

_Structure only (not in deep-profile top 40). Columns: CreationTime, CreationTime_UTC, Hour_UTC, Date_UTC, User, Activity_std, Activity, Operation, Status, Workspace, Report, Dashboard, ClientIP, Workload, Id, ObjectDisplayName_

## How tables connect

### Declared foreign keys
- `dbo.Unified_Eval_Data.solution_id` → `dbo.Eval_Solutions.solution_id` (FK_Unified_Eval_Data_Solutions)
- `di.audit_log.recommendation_id` → `di.agent_recommendations.id` (FK_di_audit_log_recommendation_id)
- `mars.shelf_sku_daily.visit_id` → `mars.shelf_visit.visit_id` (FK_shelf_sku_daily_visit)
- `ase.contracts.service_line_id` → `ase.service_lines.service_line_id` (FK__contracts__servi__511AFFBC)
- `dbo.Purchase.CustomerID` → `dbo.Customer.CustomerID` (FK__Purchase__Custom__4B7734FF)
- `ase.contracts.client_id` → `ase.clients.client_id` (FK__contracts__clien__5026DB83)
- `ase.customer_monthly.client_id` → `ase.clients.client_id` (FK__customer___clien__53F76C67)
- `ase.client_revenue_monthly.client_id` → `ase.clients.client_id` (FK__client_re__clien__59B045BD)
- `dbo.Purchase.ProductID` → `dbo.Product.ProductID` (FK__Purchase__Produc__4A8310C6)
- `dbo.Attributes.ProductID` → `dbo.Product.ProductID` (FK__Attribute__Produ__4E53A1AA)
- `ase.contract_projects.contract_id` → `ase.contracts.contract_id` (FK__contract___contr__56D3D912)
- `ase.client_revenue_monthly.contract_id` → `ase.contracts.contract_id` (FK__client_re__contr__5AA469F6)
- `di.new_employees.event_id` → `di.change_events.id` (FK_di_new_employees_event_id)
- `di.employee_exits.event_id` → `di.change_events.id` (FK_di_employee_exits_event_id)
- `di.agent_runs.event_id` → `di.change_events.id` (FK_di_agent_runs_event_id)
- `di.agent_recommendations.event_id` → `di.change_events.id` (FK_di_agent_recommendations_event_id)
- `di.audit_log.event_id` → `di.change_events.id` (FK_di_audit_log_event_id)
- `di.expenses.event_id` → `di.change_events.id` (FK_di_expenses_event_id)
- `di.revenue_entries.event_id` → `di.change_events.id` (FK_di_revenue_entries_event_id)
- `di.sla_incidents.event_id` → `di.change_events.id` (FK_di_sla_incidents_event_id)
- `di.overtime_entries.event_id` → `di.change_events.id` (FK_di_overtime_entries_event_id)
- `di.new_projects.event_id` → `di.change_events.id` (FK_di_new_projects_event_id)
- `dbo.order_items.product_id` → `dbo.products.product_id` (FK__order_ite__produ__64CCF2AE)
- `dbo.orders.customer_id` → `dbo.customers.customer_id` (FK__orders__customer__60FC61CA)
- `dbo.order_items.order_id` → `dbo.orders.order_id` (FK__order_ite__order__63D8CE75)
- `di.project_demand.project_id` → `di.new_projects.project_id` (FK_di_project_demand_project_id)

### Inferred joins (≥90% sample overlap)
- `dbo.stocks.id` ↔ `dbo.HRs6.ID` overlap=1.0 — ≥90% overlap on DISTINCT TOP sample (guess — verify cardinality)
- `retail.Payments.payment_id` ↔ `retail.Purchase History.payment_id` overlap=1.0 — ≥90% overlap on DISTINCT TOP sample (guess — verify cardinality)
- `ase.project_skill_demand.project_skill_demand_id` ↔ `dbo.GCC_Hackathon_project_skill_demand.project_skill_demand_id` overlap=1.0 — ≥90% overlap on DISTINCT TOP sample (guess — verify cardinality)
- `ase.project_skill_demand.project_id` ↔ `dbo.GCC_Hackathon_project_skill_demand.project_id` overlap=1.0 — ≥90% overlap on DISTINCT TOP sample (guess — verify cardinality)
- `ase.project_skill_demand.project_id` ↔ `ase.contract_projects.project_id` overlap=1.0 — ≥90% overlap on DISTINCT TOP sample (guess — verify cardinality)
- `ase.project_skill_demand.project_id` ↔ `dbo.GCC_Hackathon_contract_projects.project_id` overlap=1.0 — ≥90% overlap on DISTINCT TOP sample (guess — verify cardinality)
- `dbo.GCC_Hackathon_project_skill_demand.project_id` ↔ `ase.contract_projects.project_id` overlap=1.0 — ≥90% overlap on DISTINCT TOP sample (guess — verify cardinality)
- `dbo.GCC_Hackathon_project_skill_demand.project_id` ↔ `dbo.GCC_Hackathon_contract_projects.project_id` overlap=1.0 — ≥90% overlap on DISTINCT TOP sample (guess — verify cardinality)
- `ase.contract_projects.project_id` ↔ `dbo.GCC_Hackathon_contract_projects.project_id` overlap=1.0 — ≥90% overlap on DISTINCT TOP sample (guess — verify cardinality)
- `ase.client_revenue_monthly.revenue_record_id` ↔ `dbo.GCC_Hackathon_client_revenue_monthly (1).revenue_record_id` overlap=1.0 — ≥90% overlap on DISTINCT TOP sample (guess — verify cardinality)
- `ase.client_revenue_monthly.client_id` ↔ `dbo.GCC_Hackathon_client_revenue_monthly (1).client_id` overlap=1.0 — ≥90% overlap on DISTINCT TOP sample (guess — verify cardinality)
- `ase.client_revenue_monthly.client_id` ↔ `ase.customer_monthly.client_id` overlap=1.0 — ≥90% overlap on DISTINCT TOP sample (guess — verify cardinality)
- `dbo.GCC_Hackathon_client_revenue_monthly (1).client_id` ↔ `ase.customer_monthly.client_id` overlap=1.0 — ≥90% overlap on DISTINCT TOP sample (guess — verify cardinality)
- `ase.client_revenue_monthly.contract_id` ↔ `dbo.GCC_Hackathon_client_revenue_monthly (1).contract_id` overlap=1.0 — ≥90% overlap on DISTINCT TOP sample (guess — verify cardinality)
- `ase.client_revenue_monthly.contract_id` ↔ `ase.contract_projects.contract_id` overlap=1.0 — ≥90% overlap on DISTINCT TOP sample (guess — verify cardinality)
- `ase.client_revenue_monthly.contract_id` ↔ `dbo.GCC_Hackathon_contract_projects.contract_id` overlap=1.0 — ≥90% overlap on DISTINCT TOP sample (guess — verify cardinality)
- `dbo.GCC_Hackathon_client_revenue_monthly (1).contract_id` ↔ `ase.contract_projects.contract_id` overlap=1.0 — ≥90% overlap on DISTINCT TOP sample (guess — verify cardinality)
- `dbo.GCC_Hackathon_client_revenue_monthly (1).contract_id` ↔ `dbo.GCC_Hackathon_contract_projects.contract_id` overlap=1.0 — ≥90% overlap on DISTINCT TOP sample (guess — verify cardinality)
- `ase.contract_projects.contract_id` ↔ `dbo.GCC_Hackathon_contract_projects.contract_id` overlap=1.0 — ≥90% overlap on DISTINCT TOP sample (guess — verify cardinality)
- `ase.contract_projects.contract_project_id` ↔ `dbo.GCC_Hackathon_contract_projects.contract_project_id` overlap=1.0 — ≥90% overlap on DISTINCT TOP sample (guess — verify cardinality)

### Mermaid ER (declared FKs + top inferred)
```mermaid
erDiagram
  dbo_Unified_Eval_Data }o--|| dbo_Eval_Solutions : fk
  di_audit_log }o--|| di_agent_recommendations : fk
  mars_shelf_sku_daily }o--|| mars_shelf_visit : fk
  ase_contracts }o--|| ase_service_lines : fk
  dbo_Purchase }o--|| dbo_Customer : fk
  ase_contracts }o--|| ase_clients : fk
  ase_customer_monthly }o--|| ase_clients : fk
  ase_client_revenue_monthly }o--|| ase_clients : fk
  dbo_Purchase }o--|| dbo_Product : fk
  dbo_Attributes }o--|| dbo_Product : fk
  ase_contract_projects }o--|| ase_contracts : fk
  ase_client_revenue_monthly }o--|| ase_contracts : fk
  di_new_employees }o--|| di_change_events : fk
  di_employee_exits }o--|| di_change_events : fk
  di_agent_runs }o--|| di_change_events : fk
  di_agent_recommendations }o--|| di_change_events : fk
  di_audit_log }o--|| di_change_events : fk
  di_expenses }o--|| di_change_events : fk
  di_revenue_entries }o--|| di_change_events : fk
  di_sla_incidents }o--|| di_change_events : fk
  di_overtime_entries }o--|| di_change_events : fk
  di_new_projects }o--|| di_change_events : fk
  dbo_order_items }o--|| dbo_products : fk
  dbo_orders }o--|| dbo_customers : fk
  dbo_order_items }o--|| dbo_orders : fk
  di_project_demand }o--|| di_new_projects : fk
  dbo_stocks }o--o| dbo_HRs6 : inferred
  retail_Payments }o--o| retail_Purchase History : inferred
  ase_project_skill_demand }o--o| dbo_GCC_Hackathon_project_skill_demand : inferred
  ase_project_skill_demand }o--o| ase_contract_projects : inferred
  ase_project_skill_demand }o--o| dbo_GCC_Hackathon_contract_projects : inferred
  dbo_GCC_Hackathon_project_skill_demand }o--o| ase_contract_projects : inferred
  dbo_GCC_Hackathon_project_skill_demand }o--o| dbo_GCC_Hackathon_contract_projects : inferred
  ase_contract_projects }o--o| dbo_GCC_Hackathon_contract_projects : inferred
  ase_client_revenue_monthly }o--o| dbo_GCC_Hackathon_client_revenue_monthly (1) : inferred
  ase_client_revenue_monthly }o--o| ase_customer_monthly : inferred
  dbo_GCC_Hackathon_client_revenue_monthly (1) }o--o| ase_customer_monthly : inferred
  ase_client_revenue_monthly }o--o| ase_contract_projects : inferred
  ase_client_revenue_monthly }o--o| dbo_GCC_Hackathon_contract_projects : inferred
  dbo_GCC_Hackathon_client_revenue_monthly (1) }o--o| ase_contract_projects : inferred
  dbo_GCC_Hackathon_client_revenue_monthly (1) }o--o| dbo_GCC_Hackathon_contract_projects : inferred
```

## Business glossary

### sales
- **Pick:** `Unified_email.orders.Total_Amount` — Highest name/role score among deep-profiled tables (guess — verify)
  - candidate `Unified_email.orders.Total_Amount` score=3 role=measure/amount (guess — verify)
  - candidate `dbo.orders.total_amount` score=3 role=measure/amount (guess — verify)
  - candidate `mars.Mars_Sales_Data.Order_ID` score=2 role=id/code (guess — verify)
  - candidate `mars.Mars_Sales_Data.Order_Status` score=2 role=dimension (guess — verify)
  - candidate `mars.Mars_Sales_Data.Ordered_Qty` score=2 role=measure/quantity (guess — verify)

### revenue
- **Pick:** `mars.Mars_Sales_Data.Discount_Amount` — Highest name/role score among deep-profiled tables (guess — verify)
  - candidate `mars.Mars_Sales_Data.Discount_Amount` score=2 role=measure/amount (guess — verify)
  - candidate `mars.Mars_Sales_Data.Total_Sales_Value` score=2 role=measure/amount (guess — verify)
  - candidate `ase.client_revenue_monthly.revenue_record_id` score=2 role=measure/amount (guess — verify)
  - candidate `ase.client_revenue_monthly.recognized_revenue_inr` score=2 role=measure/amount (guess — verify)
  - candidate `ase.client_revenue_monthly.planned_revenue_inr` score=2 role=measure/amount (guess — verify)

### stock
- **Pick:** `retail.Products.stock_quantity` — Highest name/role score among deep-profiled tables (guess — verify)
  - candidate `northern_trust_data.securities_borrow_inventory.available_shares` score=2 role=numeric (guess — verify)
  - candidate `northern_trust_data.securities_borrow_inventory.available_notional_usd` score=2 role=numeric (guess — verify)
  - candidate `northern_trust_data.securities_borrow_inventory.overnight_available` score=2 role=attribute (guess — verify)
  - candidate `mars.Mars_Sales_Data.Current_Stock` score=1 role=numeric (guess — verify)
  - candidate `mars.Mars_Sales_Data.Out_Of_Stock` score=1 role=attribute (guess — verify)

### inventory
- **Pick:** `mars.Mars_Sales_Data.Current_Stock` — Highest name/role score among deep-profiled tables (guess — verify)
  - candidate `mars.Mars_Sales_Data.Current_Stock` score=1 role=numeric (guess — verify)
  - candidate `mars.Mars_Sales_Data.Out_Of_Stock` score=1 role=attribute (guess — verify)
  - candidate `mars.shelf_sku_daily.stock_status` score=1 role=dimension (guess — verify)
  - candidate `mars.shelf_sku_daily.restocked` score=1 role=numeric (guess — verify)
  - candidate `retail.Products.stock_quantity` score=1 role=measure/quantity (guess — verify)

### orders
- **Pick:** `Unified_email.orders.Order_ID` — Highest name/role score among deep-profiled tables (guess — verify)
  - candidate `Unified_email.orders.Order_ID` score=4 role=id/code (guess — verify)
  - candidate `dbo.orders.order_id` score=4 role=id/code (guess — verify)
  - candidate `dbo.order_items.order_id` score=3 role=id/code (guess — verify)
  - candidate `Unified_email.orders.Order_Date` score=3 role=date (guess — verify)
  - candidate `dbo.orders.order_date` score=3 role=date (guess — verify)

### price
- **Pick:** `mars.Mars_Sales_Data.Selling_Price` — Highest name/role score among deep-profiled tables (guess — verify)
  - candidate `mars.Mars_Sales_Data.Selling_Price` score=1 role=measure/amount (guess — verify)
  - candidate `mars.shelf_sku_daily.price` score=1 role=measure/amount (guess — verify)
  - candidate `retail.Products.price` score=1 role=measure/amount (guess — verify)
  - candidate `dbo.stocks.open_price` score=1 role=measure/amount (guess — verify)
  - candidate `dbo.stocks.high_price` score=1 role=measure/amount (guess — verify)

### quantity
- **Pick:** `mars.Mars_Sales_Data.Ordered_Qty` — Highest name/role score among deep-profiled tables (guess — verify)
  - candidate `mars.Mars_Sales_Data.Ordered_Qty` score=1 role=measure/quantity (guess — verify)
  - candidate `mars.Mars_Sales_Data.Delivered_Qty` score=1 role=measure/quantity (guess — verify)
  - candidate `mars.shelf_sku_daily.quantity_visible` score=1 role=measure/quantity (guess — verify)
  - candidate `retail.Products.stock_quantity` score=1 role=measure/quantity (guess — verify)
  - candidate `mars_simulator.retail_planogram_mock_data.shelf_units` score=1 role=measure/quantity (guess — verify)

### customers
- **Pick:** `ase.client_revenue_monthly.client_id` — Highest name/role score among deep-profiled tables (guess — verify)
  - candidate `ase.client_revenue_monthly.client_id` score=2 role=id/code (guess — verify)
  - candidate `dbo.GCC_Hackathon_client_revenue_monthly (1).client_id` score=2 role=id/code (guess — verify)
  - candidate `ase.customer_monthly.customer_record_id` score=2 role=id/code (guess — verify)
  - candidate `ase.customer_monthly.client_id` score=2 role=id/code (guess — verify)
  - candidate `ase.customer_monthly.customer_satisfaction_score` score=2 role=numeric (guess — verify)

### suppliers
- **Pick:** `dbo.GCC_Hackathon_ai_workload_monthly.vendor_name` — Highest name/role score among deep-profiled tables (guess — verify)
  - candidate `dbo.GCC_Hackathon_ai_workload_monthly.vendor_name` score=1 role=dimension (guess — verify)

## Data quality issues


### Numbers stored as text
- `dbo.AON_mf_sql_data.aum_in_rs_cr` parse≈98.0% bad=['-', '-']
- `dbo.AON_mf_sql_data.expenseratio_pct` parse≈88.0% bad=['-', '-', '-']
- `dbo.AON_mf_sql_data.nav` parse≈100.0% bad=[]
- `dbo.AON_mf_sql_data.c_52_weekhigh_nav` parse≈100.0% bad=[]
- `dbo.AON_mf_sql_data.c_52_weeklow_nav` parse≈100.0% bad=[]
- `dbo.AON_mf_sql_data.return_pct_1_mo` parse≈97.0% bad=['-', '-', '-']
- `dbo.AON_mf_sql_data.return_pct_3_mo` parse≈94.0% bad=['-', '-', '-']
- `dbo.AON_mf_sql_data.return_pct_6_mo` parse≈91.0% bad=['-', '-', '-']
- `dbo.AON_mf_sql_data.return_pct_1_yr` parse≈88.0% bad=['-', '-', '-']
- `dbo.AON_mf_sql_data.return_pct_2_yrs` parse≈81.0% bad=['-', '-', '-']
- `dbo.AON_mf_sql_data.alpha` parse≈88.0% bad=['-', '-', '-']
- `dbo.AON_mf_sql_data.sharpe` parse≈88.0% bad=['-', '-', '-']
- `dbo.AON_mf_sql_data.sortino` parse≈88.0% bad=['-', '-', '-']
- `dbo.AON_mf_sql_data.beta` parse≈85.0% bad=['-', '-', '-']
- `dbo.AON_mf_sql_data.standard_deviation` parse≈88.0% bad=['-', '-', '-']

### Dates stored as text
- `ecommerce.user_table.created_at` format=YYYY-MM-DD parse≈100.0%
- `ecommerce.user_table.updated_at` format=YYYY-MM-DD parse≈100.0%
- `retail.Payments.transaction_date` format=YYYY-MM-DD parse≈100.0%
- `retail.Purchase History.purchase_date` format=YYYY-MM-DD parse≈100.0%
- `dbo.KHC_OEE_Data.date` format=YYYY-MM-DD parse≈100.0%
- `retail.procurement_tables.InvoiceDate` format=MM/DD/YYYY parse≈100.0%
- `retail.procurement_tables.DueDate` format=DD-MM-YYYY parse≈100.0%
- `Unified_email.orders.Order_Date` format=YYYY-MM-DD parse≈100.0%
- `Unified_email.shipment.Order_Date` format=YYYY-MM-DD parse≈100.0%
- `Unified_email.shipment.Shipment_Date` format=YYYY-MM-DD parse≈100.0%

## Documents (Azure AI Search)

- Index: `dupont_email_demo`
- Endpoint host: `gptkb-ak4ow44qkuwqg.search.windows.net`
- Document count: 5
- Text fields: ['PDF_Name', 'documentId', 'content']
- Vector fields: ['embedding']
- Semantic configs: ['my-semantic-config']
- Topic hints from 20-doc sample: ['policy', 'safety', 'product', 'customer', 'order', 'shipping', 'compliance', 'chemical', 'boots']

## Open questions for me

1. Which Orders (or clone) table is the **canonical** fact table for `COUNT(*)` / revenue? (several share similar columns)
2. Confirm glossary picks for **stock** and **sales** (see Business glossary — currently guess — verify).
3. Are empty tables safe to ignore for NL→SQL, or are they staging?
4. Currency / unit for amount columns (USD? local?) — not in schema.
5. Document index: which field is authoritative for citations (text fields=['PDF_Name', 'documentId', 'content'])?
6. Any schemas that must be **excluded** from the agent allowlist?
7. Confirm login should remain read-only; any missing SELECT on views?







---

## Datasets (from knowledge/datasets.yaml)

### Healthcare claims (`healthcare`)
- Large flat healthcare claim/encounter style fact table.
- Answers: Patient/claim volumes, diagnoses, amounts, dates in HealthcareData.
- Tables: 1 · rows≈55500
- Docs index: None

### Food reviews (vector demo) (`food_reviews`)
- Product food reviews with embeddings support schema.
- Answers: Review text, ratings, product sentiment samples.
- Tables: 1 · rows≈10000
- Docs index: None

### Mars / shelf sales (`mars_sales`)
- Mars sales, shelf SKU daily, planogram and KPI tables.
- Answers: Sales qty/price/stock on shelf, store visits, planogram KPIs.
- Tables: 10 · rows≈6301
- Docs index: None

### Ecommerce users (`ecommerce_users`)
- Simple ecommerce user registry.
- Answers: User counts, signup/update times.
- Tables: 1 · rows≈3000
- Docs index: None

### Power BI activity (`powerbi_audit`)
- Power BI service activity / audit logs.
- Answers: Who did what in Power BI, activity volumes over time.
- Tables: 1 · rows≈2016
- Docs index: None

### Retail store & procurement (`retail_store`)
- Retail products, payments, purchases, users, procurement.
- Answers: Product stock/price, purchases, payments, suppliers/procurement.
- Tables: 7 · rows≈4260
- Docs index: None

### Voice agent telemetry (`voice_agent`)
- Wide voice-agent conversation / telemetry dump.
- Answers: Call/agent volumes and attribute distributions in voice_agent_data.
- Tables: 1 · rows≈1800
- Docs index: None

### AON mutual fund metrics (`aon_funds`)
- Mutual fund NAV, returns, risk metrics (many nvarchar numerics).
- Answers: Fund NAV, returns, Sharpe/alpha/beta style metrics.
- Tables: 1 · rows≈821
- Docs index: None

### ASE commercial (canonical) (`ase_commercial`)
- ASE clients, contracts, revenue and skill demand. Prefer ase.* over GCC_Hackathon clones.
- Answers: Client revenue, contracts, project skill demand, commercial monthly.
- Tables: 10 · rows≈1985
- Docs index: None
- Canonical clones:
  - `ase.client_revenue_monthly` — same rows+cols as GCC twin (519×8); prefer ase schema (not dbo clone name) ← exclude `dbo.GCC_Hackathon_client_revenue_monthly (1)`
  - `ase.project_skill_demand` — same rows+cols (661×6); prefer ase schema ← exclude `dbo.GCC_Hackathon_project_skill_demand`
  - `ase.contract_projects` — same rows+cols (264×5); prefer ase schema ← exclude `dbo.GCC_Hackathon_contract_projects`
  - `ase.customer_monthly` — same rows+cols (259×9); prefer ase schema ← exclude `dbo.GCC_Hackathon_customer_monthly`
  - `ase.commercial_monthly` — same rows+cols (120×17); prefer ase schema ← exclude `dbo.GCC_Hackathon_commercial_monthly`
  - `ase.contracts` — same rows+cols (32×10); prefer ase schema ← exclude `dbo.GCC_Hackathon_contracts (1)`
  - `ase.clients` — same rows+cols (12×8); prefer ase schema ← exclude `dbo.GCC_Hackathon_clients`
  - `ase.employee_profile` — same rows+cols (100×9); prefer ase schema ← exclude `dbo.GCC_Hackathon_employee_profile`
  - `ase.service_lines` — same rows+cols (7×7); prefer ase schema ← exclude `dbo.GCC_Hackathon_service_lines`
  - `ase.assumptions` — same rows+cols (11×11); prefer ase schema ← exclude `dbo.GCC_Hackathon_assumptions (1)`

### GCC hackathon extras (no ASE twin) (`gcc_hackathon_extra`)
- GCC hackathon tables without a matching ase.* canonical.
- Answers: AI workload, services, infrastructure, HR/finance/ops monthly, projects, allocations.
- Tables: 12 · rows≈2258
- Docs index: None

### Dupont email commerce (`dupont_email`)
- Industrial PPE/materials orders (Tyvek, Corian, Kevlar). Single schema dupoint_email_data.
- Answers: Dupont product orders, payments, shipments, distributors; docs via email demo index.
- Tables: 12 · rows≈152
- Docs index: dupont_email_demo
- Canonical clones:
  - `dupoint_email_data.Orders` — rows=20 cols=9; ties to docs index; Updated_email_dupoint same 20×9 (clone) ← exclude `Updated_email_dupoint.Orders`, `dbo.dupoint_email_data.Orders`, `dbo.Updated_email_dupoint.Orders`
  - `dupoint_email_data.Products` — rows=5; 100% Order Product_Name match in-schema; NOT same catalog as Intellitag ← exclude `Updated_email_dupoint.Products`, `dbo.dupoint_email_data.Products`, `dbo.Updated_email_dupoint.Products`
  - `dupoint_email_data.Customer_info` — rows=20; Updated_email twin same size ← exclude `Updated_email_dupoint.Customer_info`, `dbo.dupoint_email_data.Customer_info`, `dbo.Updated_email_dupoint.Customer_info`
  - `dupoint_email_data.Shipments` — rows=20; 100% Order_ID match to Orders ← exclude `Updated_email_dupoint.Shipments`, `dbo.dupoint_email_data.Shipments`, `dbo.Updated_email_dupoint.Shipments`
  - `dupoint_email_data.Payments` — rows=20; 100% Order_ID match to Orders ← exclude `Updated_email_dupoint.Payments`, `dbo.dupoint_email_data.Payments`, `dbo.Updated_email_dupoint.Payments`
  - `dupoint_email_data.Invoices` — rows=20; keep same schema as Orders ← exclude `Updated_email_dupoint.Invoices`, `dbo.dupoint_email_data.Invoices`, `dbo.Updated_email_dupoint.Invoices`
  - `dupoint_email_data.Distributors` — rows=5; schema-local dim ← exclude `dbo.dupoint_email_data.Distributors`, `Email_Automation.Distributors`, `dbo.Email_Automation.Distributors`
  - `dupoint_email_data.Customer_stock` — rows=17; Dupont industrial stock (0% name match to Intellitag stock) ← exclude `dbo.dupoint_email_data.Customer_stock`, `dbo.wa_email_data.Customer_stock`
  - `dupoint_email_data.Distributor_Orders` — rows=5; keep schema-local (smaller than Intellitag twin — different catalog) ← exclude `dbo.dupoint_email_data.Distributor_Orders`, `Email_Automation.Distributor_Orders`
  - `dupoint_email_data.Distributor_Products` — rows=10; schema-local ← exclude `dbo.dupoint_email_data.Distributor_Products`
  - `dupoint_email_data.Product_Pricing_History` — rows=5; schema-local ← exclude `dbo.dupoint_email_data.Product_Pricing_History`
  - `dupoint_email_data.Shipment_Tracking` — rows=5; schema-local ← exclude `dbo.dupoint_email_data.Shipment_Tracking`

### Intellitag electronics distribution (`intellitag`)
- Consumer electronics catalog (JBL, GoPro, etc.). Single schema Intellitag_data.
- Answers: Electronics product stock, distributor orders/products, invoices, pricing, shipment tracking.
- Tables: 11 · rows≈163
- Docs index: None
- Canonical clones:
  - `Intellitag_data.Orders` — rows=20 cols=10 (more cols than dupoint); electronics catalog ← exclude `dbo.Intellitag_data.Orders`
  - `Intellitag_data.Products` — rows=10 (most complete electronics list); 100% in-schema joins ← exclude `dbo.Intellitag_data.Products`
  - `Intellitag_data.Customer_stock` — rows=18 (most); 100% Product Name→Products ← exclude `dbo.Intellitag_data.Customer_stock`
  - `Intellitag_data.Distributor_Orders` — rows=10 (most vs dupoint 5) ← exclude `dbo.Intellitag_data.Distributor_Orders`, `dbo.Intellitag_data.mohit`
  - `Intellitag_data.Distributor_Products` — rows=20 (most) ← exclude `dbo.Intellitag_data.Distributor_Products`
  - `Intellitag_data.Invoices` — rows=20; Order_ID→Orders 100% ← exclude `dbo.Intellitag_data.Invoices`
  - `Intellitag_data.Payments` — rows=20 cols=7; Order_ID→Orders 100% ← exclude `dbo.Intellitag_data.Payments`
  - `Intellitag_data.Shipments` — rows=20; keep schema-local with Orders ← exclude `dbo.Intellitag_data.Shipments`
  - `Intellitag_data.Distributors` — rows=5; schema-local dim ← exclude `dbo.Intellitag_data.Distributors`
  - `Intellitag_data.Product_Pricing_History` — rows=10 (most) ← exclude `dbo.Intellitag_data.Product_Pricing_History`
  - `Intellitag_data.Shipment_Tracking` — rows=10 (most) ← exclude `dbo.Intellitag_data.Shipment_Tracking`

### Unified email commerce (`unified_email`)
- Larger email-commerce orders/payments/shipment (200 rows each).
- Answers: Order counts/amounts, payments, shipments for Unified_email.
- Tables: 3 · rows≈600
- Docs index: None
- Canonical clones:
  - `Unified_email.orders` — rows=200; dbo.Unified_email.orders is empty shadow ← exclude `dbo.Unified_email.orders`
  - `Unified_email.payments` — rows=200; dbo shadow empty ← exclude `dbo.Unified_email.payments`
  - `Unified_email.shipment` — rows=200; dbo shadow empty ← exclude `dbo.Unified_email.shipment`

### FMCG demo (`fmcg`)
- FMCG orders, products, payments, invoices, shipments.
- Answers: FMCG order/product/payment/invoice/shipment questions.
- Tables: 6 · rows≈146
- Docs index: None

### DI operations agents (`di_operations`)
- Digital-ops agent runs, audits, recommendations, HR/finance micro facts.
- Answers: Agent runs, audit trail, expenses, overtime, SLA, revenue entries.
- Tables: 13 · rows≈381
- Docs index: None

### Northern Trust securities (`northern_trust`)
- Securities borrow inventory, entitlements, fees, clients.
- Answers: Borrow inventory, client entitlements, fund fees.
- Tables: 4 · rows≈494
- Docs index: None

### Bing Copilot usage (`bing_copilot`)
- Copilot user and activity logs.
- Answers: Copilot users and activity volumes.
- Tables: 2 · rows≈63
- Docs index: None

### KHC OEE (`khc_oee`)
- Overall equipment effectiveness sample.
- Answers: OEE by date/line.
- Tables: 1 · rows≈250
- Docs index: None

### HR sample tables (`hr_samples`)
- HRs* sample dumps; HRs6 is canonical.
- Answers: HR headcount / attribute samples from HRs tables.
- Tables: 1 · rows≈322
- Docs index: None
- Canonical clones:
  - `dbo.HRs6` — most rows (322 vs 133/60/23/23); same 6 cols ← exclude `dbo.HRs`, `dbo.HRs3`, `dbo.HRs4`, `dbo.HRs5`

### Demo orders mini (`demo_orders_mini`)
- Small dbo orders/customers/products demo graph.
- Answers: Classic orders/customers/products/items demo questions.
- Tables: 9 · rows≈942
- Docs index: None

### AMH property documents (`amh_property_docs`)
- Property/tenant document triage with fines and review workflow.
- Answers: Property notices, fine amounts, urgency, review status.
- Tables: 1 · rows≈21
- Docs index: None

### HR employees & departments (`hr_employees`)
- Employee roster joined to department_info via Manager_ID (100% match).
- Answers: Headcount, salary, department budgets, managers.
- Tables: 2 · rows≈106
- Docs index: None

### Soft drinks monthly sales sheet (`soft_drinks_monthly`)
- Spreadsheet-style soft-drinks Jan–Mar sales dump (dbo.first).
- Answers: Soft-drink monthly units/revenue from the sheet.
- Tables: 1 · rows≈16
- Docs index: None

### Flights (`flights`)
- Flight schedule/price/seat availability sample.
- Answers: Flight counts, prices, routes, seat availability.
- Tables: 1 · rows≈29
- Docs index: None

### Hospital discharge notes (`hospital_discharge`)
- Patient discharge instructions (not joinable to HealthcareData).
- Answers: Discharge diagnoses, meds, follow-up.
- Tables: 1 · rows≈25
- Docs index: None

### UBO ownership registry (`ubo_ownership`)
- Ultimate beneficial owner entities, registry, ownership edges.
- Answers: UBO entities, ownership %, control type, linked entities.
- Tables: 3 · rows≈84
- Docs index: None

### Mars brand summary sheet (`mars_brand_summary`)
- Brand-level Q1 spreadsheet; NOT proven derived from Mars_Sales_Data (50% brand⊆Product_Name; Snickers qty 3245 sheet vs 64608 fact).
- Answers: Brand-level Jan–Mar units/revenue from the sheet.
- Tables: 1 · rows≈14
- Docs index: None

### Eval harness (`eval_harness`)
- **internal** — excluded from answers/retrieval/clarification
- AURIX evaluation logging tables.
- Answers: None
- Tables: 5 · rows≈325
- Docs index: None

## Search topics (LLM)

- Return policy 30-day unused/undamaged returns
- Restock/order process via DuPont supplier portal
- Custom Corian orders and 3–6 week lead times
- Chemical-resistant boots ISO 20345 compliance
- Shipping and delivery terms (standard 5–7 business days, expedited options)
- Supplier and support contact information
- Cost components for mask supply per 1,000 units
- Inventory management software and expiration tracking
- Estimated total mask cost range ($675–$2,000+ per 1,000/month)
- Bulk orders, custom sizes and branding
