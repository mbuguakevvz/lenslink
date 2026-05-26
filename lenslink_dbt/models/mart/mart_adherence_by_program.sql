with surveys as (
    select * from {{ ref('stg_followup_surveys') }}
),

beneficiaries as (
    select * from {{ ref('stg_beneficiaries') }}
),

joined as (
    select
        b.program_name,
        b.county,
        f.weeks_since_enrollment,
        count(distinct f.beneficiary_id)                  as total_surveyed,
        sum(case when f.still_wearing then 1 else 0 end)  as still_wearing,
        round(
            100.0 * sum(case when f.still_wearing then 1 else 0 end)
            / count(distinct f.beneficiary_id), 2
        )                                                  as adherence_rate_pct
    from surveys f
    join beneficiaries b on f.beneficiary_id = b.beneficiary_id
    group by b.program_name, b.county, f.weeks_since_enrollment
)

select * from joined
order by program_name, weeks_since_enrollment