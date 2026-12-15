WITH amounts AS (
    SELECT
        order_id,
        product_id,
        unit_price,
        quantity,
        discount_rate,
        unit_price * quantity as gross_amount
    FROM {{ ref('stg_order_details') }}
)
SELECT
    order_id,
    product_id,
    unit_price,
    quantity,
    discount_rate,
    gross_amount,
    gross_amount * discount_rate as discount_amount,
    {{ calculate_net_amount('gross_amount', 'discount_rate') }} as net_amount
FROM amounts
