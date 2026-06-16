# Thread Tracker Template

Use this as a spreadsheet schema.

## Columns

| Column | Meaning |
|---|---|
| keyword | buyer-intent search term |
| google_query | exact query used, usually "[keyword] site:reddit.com" |
| google_position | visible ranking position |
| thread_url | Reddit URL |
| subreddit | subreddit name |
| thread_title | title/question |
| thread_age | original post age |
| latest_activity | latest visible comment/activity |
| commentable | yes/no/uncertain |
| buyer_intent_score | 1-5 |
| ranking_value_score | 1-5 |
| relevance_score | 1-5 |
| subreddit_tolerance_score | 1-5 |
| product_fit_score | 1-5 |
| survivability_score | 1-5 |
| total_score | sum of six scores |
| status | new / approved / review / rejected / commented / removed / won |
| planned_date | date to comment |
| comment_url | permalink after posting |
| comment_status | live / removed / shadow_removed / replied / unknown |
| upvotes | latest visible upvotes |
| replies | latest visible replies |
| ai_mention_seen | yes/no |
| notes | context and cautions |

## Scoring Guide

Approved:
- total score 24+
- buyer intent 4+
- product fit 4+
- survivability 3+

Review:
- total score 18-23
- useful if rewritten carefully or answered without product mention

Reject:
- total score under 18
- product mention would feel forced
- thread is hostile to founder/vendor comments
- thread is not actually about the buying question

