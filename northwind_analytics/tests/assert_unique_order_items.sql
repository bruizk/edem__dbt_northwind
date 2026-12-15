select
    order_id,
    product_id
FROM {{ ref('int_order_items_enriched') }}
GROUP BY order_id, product_id
HAVING count(*) > 1