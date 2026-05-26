with surveys as (
    select * from {{ ref('stg_followup_surveys') }}
),

beneficiaries as (
    select * from {{ ref('stg_beneficiaries') }}
),

dropouts as (
    select
        b.program_name,
        b.age_group,
        b.gender,
        f.dropout_reason,
        f.weeks_since_enrollment  as dropout_week,
        count(*)                  as dropout_count
    from surveys f
    join beneficiaries b on f.beneficiary_id = b.beneficiary_id
    where f.still_wearing = false
      and f.dropout_reason != 'N/A'
    group by
        b.program_name, b.age_group, b.gender,
        f.dropout_reason, f.weeks_since_enrollment
)

select * from dropouts
order by dropout_count desc