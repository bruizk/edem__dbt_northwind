SELECT
    i.order_id,
    i.product_id,
    o.customer_id,
    o.order_date,
    i.unit_price,
    i.quantity,
    i.discount_rate,
    i.gross_amount,
    i.discount_amount,
    i.net_amount
FROM {{ ref('int_order_items_enriched') }} AS i
JOIN {{ ref('stg_orders') }} AS o 
ON i.order_id = o.order_id