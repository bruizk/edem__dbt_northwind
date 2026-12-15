SELECT
    trim(customer_id) as customer_id,
    order_id,
    employee_id,
    order_date,
    required_date,
    cast(freight as numeric(12, 2)) as freight_amount,
    ship_country,
    cr.sales_region
FROM {{ source('northwind', 'orders')}} as o
LEFT JOIN {{ ref('country_regions') }} as cr on o.ship_country = cr.country