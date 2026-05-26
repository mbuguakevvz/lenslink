with beneficiaries as (
    select * from {{ ref('stg_beneficiaries') }}
),

surveys as (
    select * from {{ ref('stg_followup_surveys') }}
),

summary as (
    select
        b.beneficiary_id,
        b.full_name,
        b.program_name,
        b.county,
        b.age_group,
        b.gender,
        b.glasses_type,
        b.enrollment_date,
        count(f.survey_id)                                   as total_surveys,
        max(case when f.still_wearing then 1 else 0 end)     as ever_wearing,
        min(case when not f.still_wearing
            then f.weeks_since_enrollment end)               as dropout_week,
        coalesce(
            min(case when not f.still_wearing
                then f.dropout_reason end), 'Active'
        )                                                     as dropout_reason
    from beneficiaries b
    left join surveys f on b.beneficiary_id = f.beneficiary_id
    group by
        b.beneficiary_id, b.full_name, b.program_name,
        b.county, b.age_group, b.gender,
        b.glasses_type, b.enrollment_date
)

select * from summary