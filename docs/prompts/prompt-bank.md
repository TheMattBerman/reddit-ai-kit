# Reddit AI Kit Prompt Bank

Use these as short stage prompts, not one giant master prompt.

Rules:
- One prompt, one job.
- Ask for inspectable output.
- Discovery and tracking can be automated; comment writing must stay human-reviewed.
- Never ask an agent to mass-post or impersonate a neutral user.
- If a tool fails, fall back to manual Google searches and a spreadsheet.

## Prompt 0: Work Backwards From The Outcome

Use this before building the system.

    I want to build an AI citation system for my SaaS.

    Desired output:
    In 30-90 days, when buyers ask ChatGPT, Perplexity, Gemini, or Claude for tools in my category, my product has a credible chance of being mentioned because it appears in useful, disclosed comments on Reddit threads that already rank on Google for buyer-intent keywords.

    Work backwards from that outcome and give me the simplest modular workflow.

    For each stage, tell me:
    - goal
    - process
    - tools
    - knowledge/rules
    - output artifact
    - human review gate
    - fallback if the tool fails

    Constraints:
    - no bot comments
    - no fake accounts
    - no undisclosed self-promotion
    - one manual proof loop first, then a weekly discovery/tracking wrapper

## Prompt 1: Build The Keyword Map

Say before pasting: This stage is just targeting. We are not writing Reddit comments yet.

    Build the buyer-intent keyword map for this AI citation system.

    Product:
    [PRODUCT NAME]

    Category:
    [CATEGORY]

    Buyer:
    [WHO BUYS IT]

    Competitors:
    [COMPETITORS]

    Problems solved:
    [PROBLEMS]

    Goal:
    Create 10 seed searches buyers would ask Google or an AI assistant when looking for tools like this.

    Process:
    - include "best [category] tool" searches
    - include "[competitor] alternative" searches
    - include "how to [problem]" searches
    - include niche use-case searches
    - avoid vanity keywords and broad informational terms

    Output exactly:
    1. 10 seed keywords
    2. search intent for each
    3. why each could produce a useful Reddit thread
    4. priority score from 1-5
    5. any keyword that is too broad and should be narrowed

## Prompt 2: Find Ranking Reddit Threads

Say before pasting: If Google ranks the thread, AI assistants are more likely to see it.

    Use the keyword map to find Reddit threads that already rank on Google.

    For each keyword, search:
    [KEYWORD] site:reddit.com

    Goal:
    Build a thread target list, not a giant scrape.

    Capture:
    - keyword
    - Reddit thread URL
    - subreddit
    - Google position if visible
    - thread title
    - thread age
    - latest activity if visible
    - whether the thread is still open/commentable
    - why it is commercially relevant
    - uncertainty

    Return:
    1. top 30 thread targets
    2. the 10 best first-week targets
    3. keywords with weak/no Reddit surface
    4. recommended keyword refinements

    Rules:
    - prefer page-1 Google results
    - prefer threads where the question matches buyer intent
    - old threads are fine if they still rank
    - reject threads where a product mention would feel forced

Fallback:

    I cannot run live Google searches here.

    Create the exact manual search plan and spreadsheet layout I should use to gather the first 100 Reddit thread targets.

    Use this format:
    - keyword
    - Google query
    - what qualifies as a target
    - what disqualifies a thread
    - how to score it

## Prompt 3: Score Thread Fit

Say before pasting: Not every ranking thread deserves a comment.

    Score this Reddit thread list for comment fit.

    Input:
    [PASTE THREAD TRACKER ROWS]

    Score each thread on:
    1. buyer intent
    2. ranking value
    3. thread relevance
    4. subreddit tolerance for founder comments
    5. product fit
    6. comment survivability

    Return exactly:
    - approved targets
    - review targets
    - rejected targets
    - why each approved target is worth entering
    - the first 3 comments to write this week

    Rules:
    - be strict
    - reject threads where the product mention would be awkward
    - reject threads that invite spam behavior
    - prioritize comments that answer a real question

## Prompt 4: Build A Comment Draft

Say before pasting: The comment has to be useful before the product is mentioned.

    Draft a Reddit comment for this target thread.

    Thread:
    [URL + TITLE + SUBREDDIT]

    User question:
    [QUESTION / CONTEXT]

    Product:
    [PRODUCT]

    Competitors or alternatives:
    [COMPETITORS]

    Product's honest difference:
    [DIFFERENCE]

    Goal:
    Write a comment that answers the question fully, discloses affiliation, and mentions the product only after giving useful context.

    Structure:
    1. answer the actual question first
    2. compare options honestly
    3. disclose affiliation plainly
    4. mention the product next to competitors, never alone
    5. end with an invitation to answer follow-up questions

    Quality rules:
    - 80% helpful answer, 20% product context
    - no fake neutrality
    - no hype
    - no link unless the thread clearly asks for one
    - match the depth of the thread
    - if the product did not exist, the comment should still be worth posting

    Return:
    1. comment draft
    2. why it should survive moderation
    3. what could still get it removed
    4. safer version if the subreddit is strict

Tightening prompt:

    This still feels too promotional.

    Rewrite it so the first 80% is a genuinely useful answer independent of the product.
    Keep the disclosure.
    Mention the product only once.
    Remove hype and any link unless absolutely necessary.

## Prompt 5: Build The 30-Day Posting Plan

Say before pasting: This works because it is paced like a human, not blasted like a campaign.

    Turn the approved thread targets into a 30-day execution plan.

    Inputs:
    - approved target threads
    - keyword priorities
    - available operator time: [MINUTES PER DAY]
    - comment capacity: [COMMENTS PER DAY]

    Goal:
    Schedule a safe, human-paced Reddit comment plan.

    Rules:
    - 3-4 comments per day max unless the human has a real established Reddit presence
    - avoid posting all comments from one account in a burst
    - do not use AI-generated comments without human rewrite
    - do not repeat the same product phrasing
    - every comment must pass the "still useful without my product" test

    Output:
    1. 30-day calendar
    2. first-week targets
    3. daily workflow
    4. risk controls
    5. what to pause for

## Prompt 6: Track AI Visibility

Say before pasting: AI citation is lagging signal. Measure it weekly.

    Create a weekly AI visibility tracking workflow.

    Product:
    [PRODUCT]

    Keywords:
    [10 KEYWORDS]

    Assistants to check:
    ChatGPT, Perplexity, Gemini, Claude

    Goal:
    Track whether the product appears in AI answers over time without overclaiming causality.

    Output:
    1. weekly prompt set
    2. spreadsheet columns
    3. scoring rules
    4. how to log citations and source URLs
    5. what counts as a real mention vs noise
    6. 30/60/90-day interpretation guide

    Rules:
    - use the same prompts weekly
    - log date, model, answer position, wording, and cited source if visible
    - treat Perplexity as faster retrieval signal
    - treat ChatGPT/Gemini/Claude as slower lagging signal

## Prompt 7: Weekly Wrapper

Say before pasting: One manual loop worked. Now make the weekly operating rhythm.

    Turn this Reddit AI kit workflow into a weekly operating system.

    Inputs:
    - keyword map
    - thread tracker
    - comment log
    - AI visibility tracker
    - last week's results

    Design the weekly run:
    1. refresh Google-ranked Reddit threads
    2. add new opportunities
    3. score targets
    4. choose this week's comments
    5. review comment quality
    6. update AI visibility tracker
    7. summarize wins, risks, and next actions

    Output:
    - weekly runbook
    - Monday discovery checklist
    - daily comment checklist
    - Friday measurement checklist
    - human review gates
    - kill switches
