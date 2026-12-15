{% macro calculate_net_amount(gross_amount, discount_rate)  %}
    {{ gross_amount }} * (1 - {{ discount_rate }})
{% endmacro %}