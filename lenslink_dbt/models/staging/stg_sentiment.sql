with source as (
    select * from raw.sentiment_feedback
)

select
    feedback_id,
    beneficiary_id,
    cast(feedback_date as date)  as feedback_date,
    trim(feedback_text)          as feedback_text,
    true_sentiment
from source