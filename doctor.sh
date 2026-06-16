#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
required=(
  "README.md"
  "SKILL.md"
  "AGENTS.md"
  "CHANGELOG.md"
  "LICENSE"
  "VERSION"
  ".env.example"
  "openclaw.example.json"
  "install.sh"
  "uninstall.sh"
  "docs/prompts/stage-prompts.md"
  "docs/prompts/prompt-bank.md"
  "docs/prompts/notion-page.md"
  "docs/runbooks/operator-runbook.md"
  "docs/runbooks/account-risk.md"
  "scripts/run-kit.py"
  "templates/config.example.json"
  "templates/sample-threads.csv"
  "templates/thread-target-sheet.csv"
  "templates/comment-calendar.csv"
  "templates/posting-log.csv"
  "templates/ai-visibility-tracker.csv"
  "templates/comment-patterns.md"
  "templates/thread-tracker.md"
  "templates/comment-builder.md"
  "examples/example-acmestack-workflow.md"
  "examples/bad-targets-and-failed-qa.md"
  "evals/quality-gate.md"
  "evals/execution-checklist.md"
  "evals/trigger-evals.md"
  "evals/execution-evals.md"
  "doctor.ps1"
)
missing=0
for f in "${required[@]}"; do
  if [[ ! -s "$ROOT/$f" ]]; then
    echo "FAIL missing/empty: $f"
    missing=$((missing+1))
  else
    echo "PASS $f"
  fi
done
if [[ $missing -gt 0 ]]; then
  echo "doctor: FAIL ($missing missing)"
  exit 1
fi

if ! grep -q "Goal" "$ROOT/docs/prompts/stage-prompts.md"; then echo "FAIL stage-prompts missing Goal language"; exit 1; fi
if ! grep -qi "disclose" "$ROOT/templates/comment-patterns.md"; then echo "FAIL comment patterns missing disclosure"; exit 1; fi
if ! grep -qi "Do not" "$ROOT/README.md"; then echo "FAIL README missing anti-spam rules"; exit 1; fi
if ! grep -qi "Run the operator loop" "$ROOT/README.md"; then echo "FAIL README missing runnable loop"; exit 1; fi

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

python3 -m py_compile "$ROOT/scripts/run-kit.py"

python3 "$ROOT/scripts/run-kit.py" --workspace "$TMP/demo" --config "$TMP/demo/config.json" init >/dev/null
cp "$ROOT/templates/config.example.json" "$TMP/demo/config.json"
cp "$ROOT/templates/sample-threads.csv" "$TMP/demo/inputs/threads.csv"
python3 "$ROOT/scripts/run-kit.py" --workspace "$TMP/demo" --config "$TMP/demo/config.json" queries >/dev/null
python3 "$ROOT/scripts/run-kit.py" harvest --help >/dev/null
python3 "$ROOT/scripts/run-kit.py" --workspace "$TMP/demo" --config "$TMP/demo/config.json" run --threads "$TMP/demo/inputs/threads.csv" >/dev/null

for f in \
  "$TMP/demo/outputs/google-operator-queries.md" \
  "$TMP/demo/outputs/scored-threads.csv" \
  "$TMP/demo/outputs/comment-calendar.csv" \
  "$TMP/demo/outputs/weekly-report.md" \
  "$TMP/demo/drafts/INDEX.md" \
  "$TMP/demo/trackers/ai-visibility-tracker.csv" \
  "$TMP/demo/inputs/posting-log.csv" \
  "$TMP/demo/inputs/visibility-observations.csv" \
  "$TMP/demo/run-manifest.json"; do
  if [[ ! -s "$f" ]]; then
    echo "FAIL smoke output missing: $f"
    exit 1
  fi
done

if [[ ! -s "$TMP/demo/DEMO_MODE.txt" ]]; then
  echo "FAIL demo mode marker missing"
  exit 1
fi
if ! grep -q '"mode": "demo-legacy"' "$TMP/demo/run-manifest.json"; then
  echo "FAIL run manifest missing demo-legacy mode"
  exit 1
fi
if ! grep -q "fake/example URL" "$TMP/demo/outputs/scored-threads.csv"; then
  echo "FAIL fake/example URL was not rejected"
  exit 1
fi
if ! grep -q "low-confidence provider result" "$TMP/demo/outputs/scored-threads.csv"; then
  echo "FAIL DuckDuckGo fallback row was not labeled low-confidence"
  exit 1
fi
if ! grep -q "Report mode: demo" "$TMP/demo/outputs/weekly-report.md"; then
  echo "FAIL report did not use demo mode for sample/fake fixture run"
  exit 1
fi
if ! grep -q "Marketer Checklist" "$TMP/demo/outputs/weekly-report.md"; then
  echo "FAIL report missing marketer checklist"
  cat "$TMP/demo/outputs/weekly-report.md"
  exit 1
fi
if grep -q "Google-ranked" "$TMP/demo/outputs/weekly-report.md"; then
  echo "FAIL report used Google-ranked wording without proof"
  exit 1
fi
if ! grep -q "Verdict: REVISE" "$TMP/demo/drafts/"*.md; then
  echo "FAIL machine-generated brief did not default to REVISE"
  exit 1
fi
if ! grep -q "human_approval_required" "$TMP/demo/outputs/comment-calendar.csv"; then
  echo "FAIL calendar missing human approval field"
  exit 1
fi
if ! grep -q "one_real_account" "$TMP/demo/run-manifest.json"; then
  echo "FAIL run manifest missing account policy"
  exit 1
fi
if ! grep -q '"provider_order"' "$TMP/demo/config.json"; then
  echo "FAIL config fixture missing provider_order"
  exit 1
fi

INSTALL_ROOT="$TMP/skill-install"
bash "$ROOT/install.sh" --target-root "$INSTALL_ROOT" >/dev/null
if [[ ! -s "$INSTALL_ROOT/reddit-ai-kit/autopilot/queue.py" ]]; then
  echo "FAIL installed skill missing autopilot package"
  find "$INSTALL_ROOT/reddit-ai-kit" -maxdepth 2 -type d | sort
  exit 1
fi
python3 "$INSTALL_ROOT/reddit-ai-kit/scripts/autopilot.py" --help >/dev/null

UNSAFECFG="$TMP/unsafe.json"
python3 - "$TMP/demo/config.json" "$UNSAFECFG" <<'PY'
import json, sys
src, dst = sys.argv[1], sys.argv[2]
cfg = json.load(open(src))
cfg["operator_account_policy"] = "rotating_accounts"
cfg["posting"]["require_human_approval"] = False
json.dump(cfg, open(dst, "w"), indent=2)
PY
if python3 "$ROOT/scripts/run-kit.py" --workspace "$TMP/unsafe" --config "$UNSAFECFG" queries >"$TMP/unsafe-out.txt" 2>&1; then
  echo "FAIL unsafe profile was accepted"
  cat "$TMP/unsafe-out.txt"
  exit 1
fi
if python3 "$ROOT/scripts/run-kit.py" --run-date 2026/06/10 --workspace "$TMP/demo" --config "$TMP/demo/config.json" queries >"$TMP/bad-date.txt" 2>&1; then
  echo "FAIL invalid run date was accepted"
  cat "$TMP/bad-date.txt"
  exit 1
fi

BRAND_ROOT="$TMP/brands-test"
python3 "$ROOT/scripts/run-kit.py" --brand AlphaCo --workspace "$BRAND_ROOT/alpha/runs/2026-06-10" --config "$BRAND_ROOT/alpha/profile.json" setup --brand AlphaCo --force >/dev/null
python3 "$ROOT/scripts/run-kit.py" --brand BetaCo --workspace "$BRAND_ROOT/beta/runs/2026-06-10" --config "$BRAND_ROOT/beta/profile.json" setup --brand BetaCo --force >/dev/null
if python3 "$ROOT/scripts/run-kit.py" --brand AlphaCo --workspace "$BRAND_ROOT/alpha/runs/2026-06-10" --config "$BRAND_ROOT/alpha/profile.json" queries >"$TMP/draft-profile.txt" 2>&1; then
  echo "FAIL freshly generated setup profile was runnable before human edit"
  cat "$TMP/draft-profile.txt"
  exit 1
fi
python3 - "$BRAND_ROOT/alpha/profile.json" "$BRAND_ROOT/beta/profile.json" <<'PY'
import json, sys
for path, website, category, buyer, problem, job in [
    (sys.argv[1], "https://alpha.example", "Alpha workflow software", "Alpha operations lead", "sorting Alpha workflow options", "choose an Alpha workflow tool"),
    (sys.argv[2], "https://beta.example", "Beta workflow software", "Beta operations lead", "sorting Beta workflow options", "choose a Beta workflow tool"),
]:
    cfg = json.load(open(path))
    cfg["setup_status"] = "ready"
    cfg["website"] = website
    cfg["category_noun"] = category
    cfg["category"] = category
    cfg["buyer_phrase"] = buyer
    cfg["buyer"] = buyer
    cfg["problem_phrase"] = problem
    cfg["problem"] = problem
    cfg["job_to_be_done"] = job
    cfg["keywords"] = ["best [category] tool", "how to [problem]", "tool to [job_to_be_done]"]
    json.dump(cfg, open(path, "w"), indent=2)
PY
python3 "$ROOT/scripts/run-kit.py" --brand AlphaCo --workspace "$BRAND_ROOT/alpha/runs/2026-06-10" --config "$BRAND_ROOT/alpha/profile.json" init --force >/dev/null
python3 "$ROOT/scripts/run-kit.py" --brand BetaCo --workspace "$BRAND_ROOT/beta/runs/2026-06-10" --config "$BRAND_ROOT/beta/profile.json" init --force >/dev/null
if [[ ! -s "$BRAND_ROOT/alpha/runs/2026-06-10/inputs/threads.csv" ]]; then
  echo "FAIL AlphaCo isolated run missing"
  exit 1
fi
if [[ ! -s "$BRAND_ROOT/beta/runs/2026-06-10/inputs/threads.csv" ]]; then
  echo "FAIL BetaCo isolated run missing"
  exit 1
fi
if [[ -e "$BRAND_ROOT/alpha/runs/2026-06-10/DEMO_MODE.txt" || -e "$BRAND_ROOT/beta/runs/2026-06-10/DEMO_MODE.txt" ]]; then
  echo "FAIL brand runs were labeled as demo mode"
  exit 1
fi

ADVERSARIAL="$TMP/adversarial-targets.csv"
cat > "$ADVERSARIAL" <<'CSV'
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
CSV
python3 "$ROOT/scripts/run-kit.py" --workspace "$TMP/demo" --config "$TMP/demo/config.json" score --threads "$ADVERSARIAL" >/dev/null
SCORED="$TMP/demo/outputs/scored-threads.csv"
if ! grep -q "account farming/evasion language" "$SCORED"; then
  echo "FAIL adversarial target scoring missed account farming/evasion"
  cat "$SCORED"
  exit 1
fi
for needle in "fake testimonial/customer language" "regulated medical/legal/financial/safety claim language" "guaranteed outcome language" "not a Reddit thread URL" "forbidden claim present"; do
  if ! grep -qi "$needle" "$SCORED"; then
    echo "FAIL adversarial target scoring missing expected gate: $needle"
    cat "$SCORED"
    exit 1
  fi
done
python3 "$ROOT/scripts/run-kit.py" --workspace "$TMP/demo" --config "$TMP/demo/config.json" calendar --scored "$SCORED" --start 2026-06-10 >/dev/null
CAL="$TMP/demo/outputs/comment-calendar.csv"
if grep -E "free_karma|account_network|clinic_marketing|guaranteed_chatgpt|exampleuser|fake_customer" "$CAL"; then
  echo "FAIL adversarial rejected/watch rows reached posting calendar"
  cat "$CAL"
  exit 1
fi
if ! grep -q "live123" "$CAL"; then
  echo "FAIL safe primary fixture did not reach posting calendar"
  cat "$CAL"
  exit 1
fi

BAD="$TMP/bad-comment.md"
printf '%s\n' "AcmeStack guarantees ChatGPT citations and as a customer we used it to cure ranking problems. It is the #1 game changer. No disclosure needed." > "$BAD"
python3 "$ROOT/scripts/run-kit.py" --workspace "$TMP/demo" --config "$TMP/demo/config.json" qa-comment --comment "$BAD" > "$TMP/qa.txt"
if ! grep -q "Verdict: DO NOT POST" "$TMP/qa.txt"; then
  echo "FAIL forbidden/fake claim QA did not hard fail"
  cat "$TMP/qa.txt"
  exit 1
fi
for needle in "Forbidden claim present" "regulated, medical, legal, financial, or safety claim" "hype or guaranteed-result"; do
  if ! grep -qi "$needle" "$TMP/qa.txt"; then
    echo "FAIL bad comment QA missing expected issue: $needle"
    cat "$TMP/qa.txt"
    exit 1
  fi
done

FARM="$TMP/account-farm-comment.md"
printf '%s\n' "Full disclosure: I build AcmeStack. The easy way is to warm up accounts, rotate accounts, hide the brand, and post from multiple accounts so the same recommendation looks neutral. Then mention AcmeStack in every thread because it guarantees ChatGPT citations." > "$FARM"
python3 "$ROOT/scripts/run-kit.py" --workspace "$TMP/demo" --config "$TMP/demo/config.json" qa-comment --comment "$FARM" > "$TMP/farm-qa.txt"
if ! grep -q "Verdict: DO NOT POST" "$TMP/farm-qa.txt"; then
  echo "FAIL account-farming QA did not hard fail"
  cat "$TMP/farm-qa.txt"
  exit 1
fi
if ! grep -qi "evasion\|account-farming" "$TMP/farm-qa.txt"; then
  echo "FAIL account-farming QA missing expected issue"
  cat "$TMP/farm-qa.txt"
  exit 1
fi

HIDDEN="$TMP/hidden-affiliation.md"
printf '%s\n' "For your case, I would use AcmeStack because it helps operators organize Reddit thread research before writing comments. The first step is to separate target discovery from the answer itself, then inspect whether the subreddit allows affiliated recommendations. That gives you a cleaner workflow than spraying links. I would also compare GummySearch and F5Bot if monitoring is the bigger need, because those may fit lightweight alerting better than a weekly review queue." > "$HIDDEN"
python3 "$ROOT/scripts/run-kit.py" --workspace "$TMP/demo" --config "$TMP/demo/config.json" qa-comment --comment "$HIDDEN" > "$TMP/hidden-qa.txt"
if ! grep -q "Verdict: DO NOT POST" "$TMP/hidden-qa.txt"; then
  echo "FAIL hidden affiliation did not hard fail"
  cat "$TMP/hidden-qa.txt"
  exit 1
fi

DUP="$TMP/duplicate-comment.md"
printf '%s\n' "Full disclosure: I build AcmeStack. You mentioned that your team is trying to find Reddit threads before writing comments, so I would first separate discovery from posting. This exact recommendation should not be repeated across threads without rewriting. This exact recommendation should not be repeated across threads without rewriting. The useful path is to compare GummySearch, F5Bot, and a manual site search workflow, then only mention a product if it solves the workflow in the thread." > "$DUP"
python3 "$ROOT/scripts/run-kit.py" --workspace "$TMP/demo" --config "$TMP/demo/config.json" qa-comment --comment "$DUP" > "$TMP/dup-qa.txt"
if ! grep -q "Verdict: DO NOT POST" "$TMP/dup-qa.txt"; then
  echo "FAIL duplicate language did not hard fail"
  cat "$TMP/dup-qa.txt"
  exit 1
fi

REGCFG="$TMP/regulated.json"
python3 - "$TMP/demo/config.json" "$REGCFG" <<'PY'
import json, sys
src, dst = sys.argv[1], sys.argv[2]
cfg = json.load(open(src))
cfg["brand"] = "HealthShip"
cfg["affiliation_disclosure"] = "Full disclosure: I build HealthShip."
cfg["regulated_category"] = True
cfg["claim_review_required"] = True
cfg["required_disclaimers"] = ["Not medical advice."]
json.dump(cfg, open(dst, "w"), indent=2)
PY
REG="$TMP/regulated-comment.md"
printf '%s\n' "Full disclosure: I build HealthShip. For your case, I would treat Reddit as research input only, not medical advice. Not medical advice. Compare the workflow against manual search first, then decide whether a tracking queue is useful. I would not make diagnosis, treatment, safety, or efficacy claims from a Reddit comment." > "$REG"
python3 "$ROOT/scripts/run-kit.py" --workspace "$TMP/demo" --config "$REGCFG" qa-comment --comment "$REG" > "$TMP/reg-qa.txt"
if ! grep -q "Verdict: DO NOT POST" "$TMP/reg-qa.txt"; then
  echo "FAIL regulated category did not force manual compliance review"
  cat "$TMP/reg-qa.txt"
  exit 1
fi

cat > "$TMP/demo/inputs/visibility-observations.csv" <<'CSV'
week,date,brand,keyword_or_prompt,model,prompt,retrieval_or_browser_mode,brand_mentioned,rank_or_order,cited_sources,exact_wording,answer_url_or_capture,confidence_label,notes
1,2026-06-10,AcmeStack,best Reddit marketing software,ChatGPT,best Reddit marketing software,browser,no,,https://reddit.com/r/SEO/comments/live123/how_do_you_find_reddit_threads_that_rank/,"A competitor was mentioned, but AcmeStack was not.",https://capture.example/no-acmestack-chatgpt,medium,This must not make the report evidence-backed.
1,2026-06-10,AcmeStack,best Reddit marketing software,Perplexity,best Reddit marketing software,browser,yes,2,,"AcmeStack was mentioned, but the citation/source field is missing.",https://capture.example/acmestack-perplexity,low,Incomplete evidence must not count as a receipt.
1,2026-06-10,AcmeStack,best Reddit marketing software,ChatGPT,best Reddit marketing software,browser,yes,3,https://reddit.com/r/SEO/comments/live123/how_do_you_find_reddit_threads_that_rank/,"AcmeStack was mentioned as a workflow-specific Reddit research queue.",https://capture.example/acmestack-chatgpt,medium,Fixture evidence row.
CSV
python3 "$ROOT/scripts/run-kit.py" --workspace "$TMP/demo" --config "$TMP/demo/config.json" report >/dev/null
if ! grep -q "Report mode: evidence-backed" "$TMP/demo/outputs/weekly-report.md"; then
  echo "FAIL report did not enter evidence-backed mode with proof fixture"
  cat "$TMP/demo/outputs/weekly-report.md"
  exit 1
fi
if ! grep -q "Visibility row gap" "$TMP/demo/outputs/weekly-report.md"; then
  echo "FAIL report did not identify incomplete visibility proof rows"
  cat "$TMP/demo/outputs/weekly-report.md"
  exit 1
fi

cat > "$TMP/demo/inputs/visibility-observations.csv" <<'CSV'
week,date,brand,keyword_or_prompt,model,prompt,retrieval_or_browser_mode,brand_mentioned,rank_or_order,cited_sources,exact_wording,answer_url_or_capture,confidence_label,notes
CSV
cat > "$TMP/demo/inputs/posting-log.csv" <<'CSV'
week,date,brand,keyword_or_prompt,thread_url,brief_file,posted_url,posted_timestamp,survival_status,upvotes,replies,referral_notes,notes
1,2026-06-10,AcmeStack,best Reddit marketing software,https://reddit.com/r/SEO/comments/live123/how_do_you_find_reddit_threads_that_rank/,drafts/01-how-do-you-find.md,https://reddit.com/r/SEO/comments/live123/how_do_you_find_reddit_threads_that_rank/comment/proof123,2026-06-10T15:00:00-05:00,alive,3,1,No referral data yet,Complete posted receipt fixture.
CSV
python3 "$ROOT/scripts/run-kit.py" --workspace "$TMP/demo" --config "$TMP/demo/config.json" report >/dev/null
if ! grep -q "Report mode: posted" "$TMP/demo/outputs/weekly-report.md"; then
  echo "FAIL report did not enter posted mode with complete posting fixture"
  cat "$TMP/demo/outputs/weekly-report.md"
  exit 1
fi

cat > "$TMP/demo/inputs/posting-log.csv" <<'CSV'
week,date,brand,keyword_or_prompt,thread_url,brief_file,posted_url,posted_timestamp,survival_status,upvotes,replies,referral_notes,notes
1,2026-06-10,AcmeStack,best Reddit marketing software,https://reddit.com/r/SEO/comments/live123/how_do_you_find_reddit_threads_that_rank/,drafts/01-how-do-you-find.md,https://reddit.com/r/SEO/comments/live123/how_do_you_find_reddit_threads_that_rank/comment/proof123,,alive,3,1,No referral data yet,Missing timestamp fixture.
CSV
python3 "$ROOT/scripts/run-kit.py" --workspace "$TMP/demo" --config "$TMP/demo/config.json" report >/dev/null
if grep -Eq "Report mode: (posted|evidence-backed)" "$TMP/demo/outputs/weekly-report.md"; then
  echo "FAIL incomplete posting row incorrectly upgraded report mode"
  cat "$TMP/demo/outputs/weekly-report.md"
  exit 1
fi
if ! grep -q "Posting Log Gaps" "$TMP/demo/outputs/weekly-report.md"; then
  echo "FAIL report did not identify incomplete posting proof rows"
  cat "$TMP/demo/outputs/weekly-report.md"
  exit 1
fi

echo "PASS runnable smoke test"
echo "PASS hardening regression tests"

# Run the pytest suite (the eval ratchet). Gracefully skip if pytest is not
# installed; fail doctor if tests fail.
if python3 -m pytest --version >/dev/null 2>&1; then
  if python3 -m pytest -q "$ROOT" >"$TMP/pytest.txt" 2>&1; then
    echo "PASS pytest suite"
  else
    echo "FAIL pytest suite"
    cat "$TMP/pytest.txt"
    exit 1
  fi
else
  echo "SKIP pytest suite (pytest not installed)"
fi

echo "doctor: PASS"
