SELECT
    order_id,
    product_id,
    cast(unit_price as numeric(12, 2)) as unit_price,
    quantity,
    cast(discount as numeric(9, 6)) as discount_rate
FROM {{ source('northwind', 'order_details') }}