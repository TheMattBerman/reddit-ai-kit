# Reddit AI Kit — Stage Prompts

Use these like the Boring Marketer live-build prompts: one prompt, one job. Do not paste the whole kit as one giant master prompt.

## Prompt 0 — Work Backwards From The AI Answer

Say before running:

> We are not doing Reddit marketing first. We are defining the AI answers we want to influence.

```text
I want to build a 30-day Reddit visibility system that helps my product appear in AI answers for my category.

Desired output:
When someone asks ChatGPT, Perplexity, Gemini, or Claude about my category, my product should be mentioned naturally alongside credible alternatives.

Work backwards from that output and give me the simplest modular workflow.

For each stage, tell me:
- goal
- process
- tools
- knowledge/rules

Keep it practical. I want one manual proof loop first, then a weekly repeatable system after the output is good.

My product/category:
[PRODUCT + CATEGORY]
```

Expected output:
- 5-7 stage workflow
- human review gates
- clear anti-spam boundary

---

## Prompt 1 — Build The Buyer-Intent Keyword List

Say before running:

> This stage defines the questions AI users will ask. We are not finding Reddit threads yet.

```text
Build the buyer-intent keyword list for this AI citation campaign.

Goal:
Find 10 prompts/keywords where a potential buyer would ask for tools, alternatives, or solutions in my category.

Product:
[PRODUCT]

Category:
[CATEGORY]

Competitors:
[COMPETITORS]

Customer problem:
[PROBLEM]

Process:
1. Generate 20 candidate buyer-intent queries.
2. Prioritize the 10 most useful.
3. Include a mix of:
   - best [category] tool
   - [competitor] alternative
   - how to [problem]
   - tool for [specific use case]
   - [category] for [specific buyer type]
4. For each keyword, explain buyer intent and why it is worth targeting.

Output as a table with:
- keyword / AI prompt
- intent type
- buyer stage
- likely competitors mentioned
- why it matters
- priority 1-5
```

Quality bar:
- No vanity keywords.
- No broad keywords unless they are likely to trigger tool recommendations.
- Each keyword must map to an answer where the product could credibly belong.

---

## Prompt 2 — Find Reddit Threads Google Already Ranks

Say before running:

> This stage finds the pages AI assistants are likely to read. If Google ranks the Reddit thread, it is probably in the retrieval path.

```text
Find Reddit thread targets for this AI citation campaign.

Input keywords:
[PASTE 10 KEYWORDS]

Goal:
For each keyword, find Reddit threads that already rank or are likely to rank for the query.

Manual method:
Use Google queries like:
- [keyword] site:reddit.com
- [keyword] reddit
- [competitor] alternative site:reddit.com

If live web search is available, search each keyword and collect the first 10 relevant Reddit results.
If live web search is not available, produce the exact search queries and a spreadsheet-ready research plan.

For every thread, capture:
- keyword
- thread URL
- subreddit
- thread title
- approximate Google position if known
- thread age
- last activity if visible
- relevance score 1-5
- moderation risk 1-5
- comment opportunity angle

Prioritize threads that:
- answer buyer-intent questions
- rank on page 1 or page 2
- have real discussion, not spam
- allow comparative answers
- are still open to comments

Avoid threads where:
- promotion is explicitly banned
- the question is not actually relevant
- the only way to mention us would be a forced plug
```

Fallback if search is not available:

```text
Live search is not available.
Create the exact Google operator research checklist I should run manually for these 10 keywords.
Return it as a copy/paste spreadsheet plan with the columns I need and the scoring rules.
```

---

## Prompt 3 — Score And Select The 30-Day Target Set

Say before running:

> We do not need 1,000 comments. We need the right 100 threads, then the best 30-50 to start.

```text
Score this Reddit target list and build a 30-day execution plan.

Thread list:
[PASTE THREAD TARGET SHEET]

Goal:
Choose the best targets for a 30-day manual commenting campaign.

Scoring rules:
- Intent match: 0-5
- Google visibility: 0-5
- Thread credibility: 0-5
- Product fit: 0-5
- Comment survivability: 0-5
- Spam/moderation risk: subtract 0-5

Process:
1. Score every thread.
2. Pick the top 30 primary targets.
3. Pick 20 backup targets.
4. Spread comments over 30 days at 1-4/day.
5. Avoid posting too many comments in the same subreddit too quickly.

Output:
- prioritized target table
- 30-day calendar
- backup targets
- risk notes
- what to inspect manually before posting
```

Hard rule:
Do not recommend mass posting, botting, or AI-generated comments at scale.

---

## Prompt 4 — Draft Reddit-Safe Comments

Say before running:

> This is the highest-risk stage. A useful answer comes first. The product mention comes last and must be honest.

```text
Draft Reddit-safe comments for these target threads.

Product:
[PRODUCT]

Disclosure:
[I am the founder / I work on this / I am affiliated / no affiliation]

Competitors:
[COMPETITORS]

Differentiators:
[REAL DIFFERENTIATORS]

Thread context:
[PASTE THREAD TITLE + QUESTION + TOP COMMENTS + SUBREDDIT RULES IF AVAILABLE]

Goal:
Write comments that are useful enough to survive even if my product did not exist.

Comment structure:
1. Answer the actual question first.
2. Give 2-4 concrete criteria or tradeoffs.
3. Mention competitors naturally.
4. Mention my product only if it genuinely fits.
5. Disclose affiliation clearly.
6. Do not sound like an ad.

Output:
- comment draft
- why it should survive moderation
- what could make it feel spammy
- one less-promotional variant
- one no-product variant if the product fit is weak

Test before finalizing:
If my product did not exist, would this comment still be worth posting? If no, rewrite it.
```

Tightening prompt:

```text
This reads too promotional.
Rewrite it so 80% of the value is useful advice before my product appears.
Add competitor context, disclose affiliation, remove hype, and make the product mention optional rather than forced.
```

---

## Prompt 5 — Run The Anti-Spam QA Gate

Say before running:

> Before anything goes on Reddit, we inspect it like a moderator would.

```text
QA these Reddit comments before posting.

Input:
[PASTE COMMENT DRAFTS + THREAD CONTEXT]

Check each comment for:
- answers the thread's actual question
- 80% useful advice before any product mention
- transparent disclosure if affiliated
- competitor context included
- no fake user experience
- no unverifiable claims
- no repeated template language
- matches the depth/tone of the thread
- likely to survive subreddit moderation
- would still be worth posting if the product did not exist

Return:
- pass / revise / do not post
- exact reason
- minimal edit needed
- final safe version if revise
```

Do not post comments automatically. This kit prepares drafts for human posting.

---

## Prompt 6 — Measure Weekly AI Visibility

Say before running:

> Reddit reacts in days, Google in weeks, AI in months. We measure weekly without overreacting.

```text
Set up the weekly AI visibility measurement loop.

Brand:
[BRAND]

Keywords/prompts:
[PASTE 10 PROMPTS]

Models/search assistants to check:
- ChatGPT
- Perplexity
- Gemini
- Claude

Goal:
Track whether the brand appears in AI answers over time.

Manual measurement process:
1. Ask each model each prompt once per week.
2. Use a clean/new chat when possible.
3. Record whether the brand appears.
4. Record rank/order if the answer lists tools.
5. Record citations/sources if visible.
6. Copy the exact wording around the brand mention.
7. Note uncertainty: model, date, account/browser, retrieval on/off if known.

Output:
- tracker columns
- weekly review checklist
- interpretation rules
- what counts as signal vs noise
```

Interpretation rules:
- Perplexity may move first because it retrieves live.
- ChatGPT may lag.
- One mention is not proof. Repeated mentions across prompts/models are proof.
- If comments get removed, the citation layer can disappear too.

---

## Prompt 7 — Weekly Improvement Pass

Say before running:

> This is where the system improves. We do not expand until we know what worked.

```text
Review this week's Reddit + AI citation campaign.

Inputs:
- comments posted
- thread status / upvotes / replies / removals
- traffic/referrals if available
- AI visibility tracker
- notes from manual posting

Find:
- which thread types are surviving
- which comments got replies/upvotes
- which comments were removed or risky
- which keywords are showing early AI movement
- which product mentions feel forced
- what to change next week

Output:
1. What worked
2. What failed
3. Top 5 next targets
4. Comment style changes
5. Keyword changes
6. One small improvement for next week
7. What not to automate yet
```
