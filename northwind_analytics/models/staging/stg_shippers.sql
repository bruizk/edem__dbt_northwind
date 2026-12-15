{{ config(
    materialized='incremental',
    unique_key='shipper_id',
    incremental_strategy='append'
) }}

SELECT
    shipper_id,
    company_name,
    phone
FROM {{ source('northwind', 'shippers')}}
{% if is_incremental() %}
WHERE shipper_id > (select max(shipper_id) from {{ this }})
{% endif %}