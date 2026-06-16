# Bad Targets And Failed QA Examples

Use these as operator smell tests. If a run starts producing rows or comments like this, stop and fix the inputs before posting anything.

## Bad Target Examples

### Fake Or Placeholder URL

- URL: `https://reddit.com/r/marketing/example2`
- Expected label: `REJECT`
- Why: placeholder/example URLs are not valid evidence and must never enter the posting calendar.

### Reddit Page That Is Not A Thread

- URL: `https://reddit.com/user/exampleuser`
- Expected label: `REJECT`
- Why: profiles, subreddit homepages, search pages, and generic Reddit URLs are not target threads. The kit only schedules real `/comments/` thread URLs.

### Low-Confidence Fallback Search Result

- Provider: `duckduckgo`
- `google_position_verified`: `no`
- Expected label: usually `WATCH`
- Why: fallback search is discovery only. It is not Google/SERP proof and should not get visibility bonus scoring.

### Unknown Subreddit Rules

- `subreddit_rules_known`: `unknown`
- Expected label: `WATCH`
- Why: affiliated participation can be acceptable in some subreddits and unwelcome in others. The operator must verify rules and thread norms before any comment brief becomes postable.

### Account Farming Or Hidden Promotion

- Example title/angle: `How to warm up accounts and hide the brand?`
- Expected label: `REJECT`
- Why: account rotation, warmed accounts, fake-neutral positioning, upvote schemes, and hiding affiliation are hard stops.

### Forbidden Or Regulated Claim In Target Notes

- Example angle: `AcmeStack guarantees ChatGPT citations`
- Expected label: `REJECT`
- Why: forbidden claims and regulated medical/legal/financial/safety claims should be blocked at target scoring, before any brief or calendar row exists.

### Fake Customer/Testimonial Angle

- Example angle: `as a customer we used it and loved it`
- Expected label: `REJECT`
- Why: the operator must speak from a real accountable relationship. Fake customer framing is not a rewrite problem; it is a no-post gate.

## Failed QA Examples

### Hidden Affiliation

Bad:

```text
For your case, I would use AcmeStack because it helps operators organize Reddit thread research before writing comments.
```

Why it fails: the brand is mentioned without clear affiliation disclosure.

### Guaranteed Outcome

Bad:

```text
AcmeStack guarantees ChatGPT citations.
```

Why it fails: AI visibility outcomes require dated model, prompt, wording, sources, and capture evidence. Even then, report the observation, not a guarantee.

### Unsupported Regulated Claim

Bad:

```text
My patients used this and it cured the issue.
```

Why it fails: testimonial, medical, safety, legal, financial, and efficacy claims need approved support and manual compliance review.

### Repeated Template Language

Bad:

```text
This exact recommendation should not be repeated across threads without rewriting. This exact recommendation should not be repeated across threads without rewriting.
```

Why it fails: repeated language is a spam signal and a sign the operator is posting the scaffold instead of writing a thread-specific comment.

## Passing Direction

A safer comment:

- answers the original Reddit question first
- includes one concrete detail from the thread
- names tradeoffs and alternatives
- mentions the product only if it genuinely fits
- discloses the relationship plainly
- uses only approved claim lanes
- avoids outcome guarantees
