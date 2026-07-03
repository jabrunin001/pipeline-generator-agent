{% test column_type(model, column_name, dtype) %}
select {{ column_name }} as value
from {{ model }}
where {{ column_name }} is not null
  and lower(typeof({{ column_name }})) not like lower('{{ dtype }}') || '%'
{% endtest %}
