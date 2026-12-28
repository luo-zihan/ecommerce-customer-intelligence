# Data Dictionary — raw layer (`data/raw/olist_raw.sqlite3`)

All columns are stored as **TEXT exactly as in the CSV**; empty CSV fields are stored as `''` (not NULL).
No primary keys or constraints are declared in raw. Typing/date conversion is deferred to staging.
Column names keep the source spelling (incl. `product_name_lenght`, `product_description_lenght` — DQ-011).

| Table | Source CSV | Rows | Cols | Grain (observed) | Candidate key (observed) |
|---|---|---:|---:|---|---|
| raw_customers | olist_customers_dataset.csv | 99,441 | 5 | one row per order-level customer_id | customer_id (unique); customer_unique_id = person |
| raw_geolocation | olist_geolocation_dataset.csv | 1,000,163 | 5 | coordinate sample per zip prefix | **none** — 261,831 excess full duplicates; prefix not unique |
| raw_orders | olist_orders_dataset.csv | 99,441 | 8 | order | order_id |
| raw_order_items | olist_order_items_dataset.csv | 112,650 | 7 | order line | (order_id, order_item_id) |
| raw_order_payments | olist_order_payments_dataset.csv | 103,886 | 5 | payment instalment record | (order_id, payment_sequential) |
| raw_order_reviews | olist_order_reviews_dataset.csv | 99,224 | 7 | review × order | (review_id, order_id) — review_id alone NOT unique |
| raw_products | olist_products_dataset.csv | 32,951 | 9 | product | product_id |
| raw_sellers | olist_sellers_dataset.csv | 3,095 | 4 | seller | seller_id |
| raw_category_translation | product_category_name_translation.csv | 71 | 2 | category | product_category_name |
| **Total** | | **1,550,922** | **52** | | |

## Relationships (checked by `sql/validation/C_orphans.sql`)
orders.customer_id→customers · order_items.order_id→orders · order_items.product_id→products ·
order_items.seller_id→sellers · order_payments.order_id→orders · order_reviews.order_id→orders (6 core: 0 orphans) ·
products.product_category_name→category_translation (13 product rows / 2 categories orphaned).

## Columns
- customers: customer_id, customer_unique_id, customer_zip_code_prefix (5-char text, leading zeros kept), customer_city, customer_state
- geolocation: geolocation_zip_code_prefix, geolocation_lat, geolocation_lng, geolocation_city, geolocation_state
- orders: order_id, customer_id, order_status, order_purchase_timestamp, order_approved_at, order_delivered_carrier_date, order_delivered_customer_date, order_estimated_delivery_date (format `YYYY-MM-DD HH:MM:SS`, '' = missing)
- order_items: order_id, order_item_id, product_id, seller_id, shipping_limit_date, price, freight_value (decimal text, ≤2 dp)
- order_payments: order_id, payment_sequential, payment_type, payment_installments, payment_value (decimal text, ≤2 dp)
- order_reviews: review_id, order_id, review_score ('1'..'5'), review_comment_title, review_comment_message (Portuguese free text — restricted), review_creation_date, review_answer_timestamp
- products: product_id, product_category_name, product_name_lenght, product_description_lenght, product_photos_qty, product_weight_g, product_length_cm, product_height_cm, product_width_cm
- sellers: seller_id, seller_zip_code_prefix, seller_city, seller_state
- category_translation: product_category_name, product_category_name_english
