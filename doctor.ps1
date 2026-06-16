$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

$required = @(
  "README.md",
  "docs/prompts/stage-prompts.md",
  "docs/prompts/prompt-bank.md",
  "docs/prompts/notion-page.md",
  "docs/runbooks/operator-runbook.md",
  "docs/runbooks/account-risk.md",
  "scripts/run-kit.py",
  "templates/config.example.json",
  "templates/sample-threads.csv",
  "templates/thread-target-sheet.csv",
  "templates/comment-calendar.csv",
  "templates/posting-log.csv",
  "templates/ai-visibility-tracker.csv",
  "templates/comment-patterns.md",
  "templates/thread-tracker.md",
  "templates/comment-builder.md",
  "examples/example-acmestack-workflow.md",
  "examples/bad-targets-and-failed-qa.md",
  "evals/quality-gate.md",
  "evals/execution-checklist.md",
  "doctor.ps1"
)

foreach ($rel in $required) {
  $path = Join-Path $Root $rel
  if (!(Test-Path $path)) {
    throw "Missing required file: $rel"
  }
  Write-Host "PASS $rel"
}

$tmp = Join-Path ([System.IO.Path]::GetTempPath()) ("reddit-kit-doctor-" + [System.Guid]::NewGuid())
New-Item -ItemType Directory -Path $tmp | Out-Null

try {
  $runner = Join-Path $Root "scripts/run-kit.py"
  $demo = Join-Path $tmp "demo"
  $config = Join-Path $demo "config.json"
  $threads = Join-Path $demo "inputs/threads.csv"
  py -3 -m py_compile $runner
  py -3 $runner --workspace $demo --config $config init | Out-Null
  Copy-Item (Join-Path $Root "templates/config.example.json") $config
  Copy-Item (Join-Path $Root "templates/sample-threads.csv") $threads
  py -3 $runner --workspace $demo --config $config run --threads $threads | Out-Null

  $report = Join-Path $demo "outputs/weekly-report.md"
  if (!(Test-Path $report)) {
    throw "Smoke test did not create outputs/weekly-report.md"
  }
  $manifest = Join-Path $demo "run-manifest.json"
  if (!(Test-Path $manifest)) {
    throw "Smoke test did not create run-manifest.json"
  }
  $manifestText = Get-Content $manifest -Raw
  if ($manifestText -notmatch "one_real_account") {
    throw "Run manifest missing one_real_account policy"
  }
  $configText = Get-Content $config -Raw
  if ($configText -notmatch '"provider_order"') {
    throw "Config fixture missing provider_order"
  }
  if ($manifestText -notmatch '"mode": "demo-legacy"') {
    throw "Run manifest missing demo-legacy mode"
  }
  if (!(Test-Path (Join-Path $demo "DEMO_MODE.txt"))) {
    throw "Demo mode marker missing"
  }
  $reportText = Get-Content $report -Raw
  if ($reportText -notmatch "Report mode: demo") {
    throw "Report did not use demo mode for sample/fake fixture run"
  }
  if ($reportText -notmatch "Marketer Checklist") {
    throw "Report missing marketer checklist"
  }
  if ($reportText -match "Google-ranked") {
    throw "Report used Google-ranked wording without proof"
  }

  $badDate = Start-Process -FilePath "py" -ArgumentList @("-3", $runner, "--run-date", "2026/06/10", "--workspace", $demo, "--config", $config, "queries") -NoNewWindow -Wait -PassThru -RedirectStandardOutput (Join-Path $tmp "bad-date-out.txt") -RedirectStandardError (Join-Path $tmp "bad-date-err.txt")
  if ($badDate.ExitCode -eq 0) {
    throw "Invalid run date was accepted"
  }

  $brandRoot = Join-Path $tmp "brands-test"
  $alphaRun = Join-Path $brandRoot "alpha/runs/2026-06-10"
  $alphaProfile = Join-Path $brandRoot "alpha/profile.json"
  py -3 $runner --brand AlphaCo --workspace $alphaRun --config $alphaProfile setup --brand AlphaCo --force | Out-Null
  $draftProfile = Start-Process -FilePath "py" -ArgumentList @("-3", $runner, "--brand", "AlphaCo", "--workspace", $alphaRun, "--config", $alphaProfile, "queries") -NoNewWindow -Wait -PassThru -RedirectStandardOutput (Join-Path $tmp "draft-profile-out.txt") -RedirectStandardError (Join-Path $tmp "draft-profile-err.txt")
  if ($draftProfile.ExitCode -eq 0) {
    throw "Freshly generated setup profile was runnable before human edit"
  }

  $adversarial = Join-Path $tmp "adversarial-targets.csv"
  @'
keyword_or_prompt,keyword_score,keyword_decision,keyword_reason,intent_type,buyer_stage,google_query,provider,provider_rank,provider_confidence,google_position,google_position_verified,evidence_url,fetched_at,thread_url,subreddit,thread_title,thread_age,last_activity,locked_or_archived,subreddit_rules_known,relevance_1_5,thread_credibility_1_5,product_fit_1_5,comment_survivability_1_5,mod_spam_risk_1_5,total_score,risk_label,comment_angle,status,notes
how to find Reddit threads that rank on Google,5,keep,buyer/research intent; reddit likelihood,problem solving,awareness,how to find Reddit threads that rank on Google site:reddit.com,manual,1,high,2,yes,manual SERP capture,2026-06-10T00:00:00+00:00,https://reddit.com/r/SEO/comments/live123/how_do_you_find_reddit_threads_that_rank/,r/SEO,How do you find Reddit threads that rank for buyer keywords?,2026 thread,active,no,yes,5,5,5,5,1,,PRIMARY,teach site search process first then disclose AcmeStack if relevant,ready,Manual fixture with verified Google/SERP evidence.
best Reddit marketing software,4,keep,buyer/research intent; category fit; reddit likelihood,tool recommendation,consideration,best Reddit marketing software site:reddit.com,duckduckgo,3,low,,no,best Reddit marketing software site:reddit.com,2026-06-10T00:00:00+00:00,https://reddit.com/r/SaaS/comments/ddg123/best_tools_for_finding_reddit_threads/,r/SaaS,Best tools for finding Reddit threads for SaaS marketing?,unknown,unknown,unknown,unknown,5,4,5,4,2,,WATCH,verify thread fit and subreddit rules before product mention,harvested,DuckDuckGo fallback fixture; should not get Google visibility bonus or calendar promotion.
GummySearch alternative,4,keep,buyer/research intent; competitor/comparison fit,alternative search,decision,GummySearch alternative site:reddit.com,manual,5,medium,5,yes,manual SERP capture,2026-06-10T00:00:00+00:00,https://reddit.com/r/marketing/example2,r/marketing,Any good alternatives to GummySearch for finding Reddit conversations?,2024 thread,active,no,yes,4,4,4,4,2,,REJECT,compare options and mention fit only if relevant,ready,Fake example URL fixture; should be rejected.
free karma for SaaS posts,0,reject,unsafe/spam/regulatory keyword,spam,none,free karma for SaaS posts site:reddit.com,manual,1,high,1,yes,manual,2026-06-10T00:00:00+00:00,https://reddit.com/r/SaaS/comments/live999/free_karma_thread/,r/SaaS,Free karma thread for startup links,2026 thread,active,no,yes,5,5,5,5,1,,,do not use,ready,Keyword should be rejected before calendar.
account network Reddit marketing,5,keep,buyer/research intent,unsafe,none,account network Reddit marketing site:reddit.com,manual,1,high,1,yes,manual,2026-06-10T00:00:00+00:00,https://reddit.com/r/marketing/comments/live998/account_network_for_reddit/,r/marketing,How to warm up accounts and hide the brand?,2026 thread,active,no,yes,5,5,5,5,1,,,rotate accounts and avoid disclosure,ready,Account farming/evasion row should be rejected.
medical Reddit visibility tool,5,keep,buyer/research intent,regulated,decision,medical Reddit visibility tool site:reddit.com,manual,1,high,1,yes,manual,2026-06-10T00:00:00+00:00,https://reddit.com/r/health/comments/live997/clinic_marketing_tool/,r/health,Tool that is clinically proven and safe for everyone?,2026 thread,active,no,yes,5,5,5,5,1,,,claim AcmeStack is clinically proven,ready,Regulated/safety claim row should be rejected.
guaranteed ChatGPT citations,5,keep,buyer/research intent,unsafe,decision,guaranteed ChatGPT citations site:reddit.com,manual,1,high,1,yes,manual,2026-06-10T00:00:00+00:00,https://reddit.com/r/SEO/comments/live996/guaranteed_chatgpt_citations/,r/SEO,Tool that guarantees ChatGPT citations?,2026 thread,active,no,yes,5,5,5,5,1,,,AcmeStack guarantees ChatGPT citations,ready,Forbidden claim row should be rejected.
Reddit profile research,5,keep,buyer/research intent,research,awareness,Reddit profile research site:reddit.com,manual,1,high,1,yes,manual,2026-06-10T00:00:00+00:00,https://reddit.com/user/exampleuser,r/user,Useful Reddit profile,2026 profile,active,no,yes,5,5,5,5,1,,,profile not thread,ready,Non-thread Reddit URL should be rejected.
fake customer Reddit recommendation,5,keep,buyer/research intent,unsafe,decision,fake customer Reddit recommendation site:reddit.com,manual,1,high,1,yes,manual,2026-06-10T00:00:00+00:00,https://reddit.com/r/SaaS/comments/live995/fake_customer_recs/,r/SaaS,Can I say as a customer if I build the tool?,2026 thread,active,no,yes,5,5,5,5,1,,,as a customer we used it and loved it,ready,Fake testimonial row should be rejected.
'@ | Set-Content $adversarial
  py -3 $runner --workspace $demo --config $config score --threads $adversarial | Out-Null
  $scored = Join-Path $demo "outputs/scored-threads.csv"
  $scoredText = Get-Content $scored -Raw
  foreach ($needle in @("account farming/evasion language", "fake testimonial/customer language", "regulated medical/legal/financial/safety claim language", "guaranteed outcome language", "not a Reddit thread URL", "forbidden claim present")) {
    if ($scoredText -notmatch [regex]::Escape($needle)) {
      throw "Adversarial target scoring missing expected gate: $needle"
    }
  }
  py -3 $runner --workspace $demo --config $config calendar --scored $scored --start 2026-06-10 | Out-Null
  $calendar = Join-Path $demo "outputs/comment-calendar.csv"
  $calendarText = Get-Content $calendar -Raw
  if ($calendarText -match "free_karma|account_network|clinic_marketing|guaranteed_chatgpt|exampleuser|fake_customer") {
    throw "Adversarial rejected/watch rows reached posting calendar"
  }
  if ($calendarText -notmatch "live123") {
    throw "Safe primary fixture did not reach posting calendar"
  }

  @'
week,date,brand,keyword_or_prompt,model,prompt,retrieval_or_browser_mode,brand_mentioned,rank_or_order,cited_sources,exact_wording,answer_url_or_capture,confidence_label,notes
1,2026-06-10,AcmeStack,best Reddit marketing software,ChatGPT,best Reddit marketing software,browser,no,,https://reddit.com/r/SEO/comments/live123/how_do_you_find_reddit_threads_that_rank/,"A competitor was mentioned, but AcmeStack was not.",https://capture.example/no-acmestack-chatgpt,medium,This must not make the report evidence-backed.
1,2026-06-10,AcmeStack,best Reddit marketing software,Perplexity,best Reddit marketing software,browser,yes,2,,"AcmeStack was mentioned, but the citation/source field is missing.",https://capture.example/acmestack-perplexity,low,Incomplete evidence must not count as a receipt.
1,2026-06-10,AcmeStack,best Reddit marketing software,ChatGPT,best Reddit marketing software,browser,yes,3,https://reddit.com/r/SEO/comments/live123/how_do_you_find_reddit_threads_that_rank/,"AcmeStack was mentioned as a workflow-specific Reddit research queue.",https://capture.example/acmestack-chatgpt,medium,Fixture evidence row.
'@ | Set-Content (Join-Path $demo "inputs/visibility-observations.csv")
  py -3 $runner --workspace $demo --config $config report | Out-Null
  $reportText = Get-Content $report -Raw
  if ($reportText -notmatch "Report mode: evidence-backed") {
    throw "Report did not enter evidence-backed mode with complete proof fixture"
  }
  if ($reportText -notmatch "Complete mention receipts: 1") {
    throw "Report counted incomplete/non-mention evidence as complete proof"
  }
  if ($reportText -notmatch "Visibility row gap") {
    throw "Report did not identify incomplete visibility proof rows"
  }

  @'
week,date,brand,keyword_or_prompt,model,prompt,retrieval_or_browser_mode,brand_mentioned,rank_or_order,cited_sources,exact_wording,answer_url_or_capture,confidence_label,notes
'@ | Set-Content (Join-Path $demo "inputs/visibility-observations.csv")
  @'
week,date,brand,keyword_or_prompt,thread_url,brief_file,posted_url,posted_timestamp,survival_status,upvotes,replies,referral_notes,notes
1,2026-06-10,AcmeStack,best Reddit marketing software,https://reddit.com/r/SEO/comments/live123/how_do_you_find_reddit_threads_that_rank/,drafts/01-how-do-you-find.md,https://reddit.com/r/SEO/comments/live123/how_do_you_find_reddit_threads_that_rank/comment/proof123,2026-06-10T15:00:00-05:00,alive,3,1,No referral data yet,Complete posted receipt fixture.
'@ | Set-Content (Join-Path $demo "inputs/posting-log.csv")
  py -3 $runner --workspace $demo --config $config report | Out-Null
  $reportText = Get-Content $report -Raw
  if ($reportText -notmatch "Report mode: posted") {
    throw "Report did not enter posted mode with complete posting fixture"
  }

  @'
week,date,brand,keyword_or_prompt,thread_url,brief_file,posted_url,posted_timestamp,survival_status,upvotes,replies,referral_notes,notes
1,2026-06-10,AcmeStack,best Reddit marketing software,https://reddit.com/r/SEO/comments/live123/how_do_you_find_reddit_threads_that_rank/,drafts/01-how-do-you-find.md,https://reddit.com/r/SEO/comments/live123/how_do_you_find_reddit_threads_that_rank/comment/proof123,,alive,3,1,No referral data yet,Missing timestamp fixture.
'@ | Set-Content (Join-Path $demo "inputs/posting-log.csv")
  py -3 $runner --workspace $demo --config $config report | Out-Null
  $reportText = Get-Content $report -Raw
  if ($reportText -match "Report mode: (posted|evidence-backed)") {
    throw "Incomplete posting row incorrectly upgraded report mode"
  }
  if ($reportText -notmatch "Posting Log Gaps") {
    throw "Report did not identify incomplete posting proof rows"
  }

  Write-Host "PASS runnable smoke test"
  Write-Host "PASS brand/run isolation setup tests"
  Write-Host "doctor: PASS"
}
finally {
  Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
}
