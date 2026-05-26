with source as (
    select * from raw.followup_surveys
)

select
    survey_id,
    beneficiary_id,
    cast(survey_date as date)        as survey_date,
    weeks_since_enrollment,
    cast(still_wearing as boolean)   as still_wearing,
    wearing_frequency,
    coalesce(dropout_reason, 'N/A')  as dropout_reason,
    glasses_condition
from source