SELECT
    trim(customer_id) as customer_id,
    order_id,
    employee_id,
    order_date,
    required_date,
    cast(freight as numeric(12, 2)) as freight_amount
FROM {{ source('northwind', 'orders')}}