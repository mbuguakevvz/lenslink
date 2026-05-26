with source as (
    select * from raw.beneficiaries
)

select
    beneficiary_id,
    trim(name)                            as full_name,
    age_group,
    gender,
    county,
    program_name,
    glasses_type,
    cast(enrollment_date as date)         as enrollment_date,
    year(cast(enrollment_date as date))   as enrollment_year,
    month(cast(enrollment_date as date))  as enrollment_month
from source