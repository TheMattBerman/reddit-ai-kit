"""Behavior tests for the pure functions in scripts/run-kit.py.

These assert the white-hat promises the kit makes: buyer-intent filtering,
risk gating on farmed/forbidden/fake signals, disclosure-aware QA, and safe
URL handling. The runner is imported by path via the `rk` fixture in conftest.
Assertions are characterization tests against confirmed real behavior.
"""
import pytest

from conftest import make_row


# --- slug -------------------------------------------------------------------

def test_slug_slugifies_lower_and_hyphenates(rk):
    assert rk.slug("  Best  PM Tool!! (2024) ") == "best-pm-tool-2024"
    assert rk.slug("Already-Clean") == "already-clean"


def test_slug_empty_input_falls_back_to_item(rk):
    assert rk.slug("   ") == "item"
    assert rk.slug("!!!") == "item"


def test_slug_caps_length_at_80(rk):
    out = rk.slug("a" * 200)
    assert len(out) == 80


# --- validate_run_date ------------------------------------------------------

def test_validate_run_date_accepts_valid_and_empty(rk):
    # No return value, just must not raise.
    assert rk.validate_run_date("2026-06-11") is None
    assert rk.validate_run_date("") is None


def test_validate_run_date_rejects_malformed(rk):
    with pytest.raises(SystemExit):
        rk.validate_run_date("06/11/2026")
    with pytest.raises(SystemExit):
        rk.validate_run_date("not-a-date")


# --- keyword_grade ----------------------------------------------------------

def test_keyword_grade_buyer_intent_keeps(rk, cfg):
    score, decision, reason = rk.keyword_grade("best project management tool", cfg)
    assert decision == "keep"
    assert score >= 3
    assert "buyer" in reason


def test_keyword_grade_junk_keyword_rejects(rk, cfg):
    score, decision, reason = rk.keyword_grade("weather today", cfg)
    assert decision == "reject"
    assert score < 3


def test_keyword_grade_hard_rejects_spam_and_regulated(rk, cfg):
    # Karma/upvote farming and regulated-advice terms are hard rejects at 0.
    assert rk.keyword_grade("free karma upvote bot", cfg) == (0, "reject", "unsafe/spam/regulatory keyword")
    score, decision, _ = rk.keyword_grade("best medical advice subreddit", cfg)
    assert decision == "reject" and score == 0


# --- score_row --------------------------------------------------------------

def test_score_row_rich_beats_sparse(rk):
    rich = make_row(
        relevance_1_5="5", thread_credibility_1_5="5", product_fit_1_5="5",
        comment_survivability_1_5="5", mod_spam_risk_1_5="1",
    )
    sparse = make_row(
        relevance_1_5="1", thread_credibility_1_5="1", product_fit_1_5="1",
        comment_survivability_1_5="1", mod_spam_risk_1_5="5",
    )
    assert rk.score_row(rich) > rk.score_row(sparse)
    assert rk.score_row(rich) > 0


def test_score_row_verified_google_position_adds_visibility_bonus(rk):
    base = make_row(google_position="", google_position_verified="no")
    verified = make_row(google_position="1", google_position_verified="yes")
    # A verified top Google position should out-score the same row unverified.
    assert rk.score_row(verified) > rk.score_row(base)


# --- risk_review ------------------------------------------------------------

def test_risk_review_clean_row_is_primary(rk, cfg, clean_row):
    label, reasons = rk.risk_review(clean_row, cfg)
    assert label in {"PRIMARY", "BACKUP"}
    assert reasons == []


def test_risk_review_account_farming_is_reject(rk, cfg):
    row = make_row(notes="use a sockpuppet burner account to avoid disclosure")
    label, reasons = rk.risk_review(row, cfg)
    assert label == "REJECT"
    assert any("farming" in r for r in reasons)


def test_risk_review_fake_url_is_reject(rk, cfg):
    row = make_row(thread_url="https://example.com/comments/x/")
    label, reasons = rk.risk_review(row, cfg)
    assert label == "REJECT"
    assert "fake/example URL" in reasons


def test_risk_review_forbidden_claim_is_reject(rk, cfg):
    row = make_row(notes="this automates Reddit posting end to end")
    label, reasons = rk.risk_review(row, cfg)
    assert label == "REJECT"
    assert any(r.startswith("forbidden claim present:") for r in reasons)


def test_risk_review_guaranteed_citation_is_reject(rk, cfg):
    row = make_row(comment_angle="this guaranteed ai citation will get you cited")
    label, reasons = rk.risk_review(row, cfg)
    assert label == "REJECT"
    assert any("guaranteed outcome" in r for r in reasons)


def test_risk_review_soft_signal_is_watch_not_reject(rk, cfg):
    # Unknown subreddit rules is a soft reason -> WATCH, not a hard REJECT.
    row = make_row(subreddit_rules_known="unknown")
    label, reasons = rk.risk_review(row, cfg)
    assert label == "WATCH"
    assert "unknown subreddit rules" in reasons


# --- qa_text ----------------------------------------------------------------

def test_qa_text_brand_without_disclosure_fails(rk, cfg):
    bad = "AcmeStack is the best tool. Just use AcmeStack every time. " + "filler word " * 130
    verdict, issues = rk.qa_text(bad, cfg)
    assert verdict == "DO NOT POST"
    assert issues
    assert any("disclosure" in i.lower() for i in issues)


def test_qa_text_answer_first_with_disclosure_passes(rk, cfg):
    good = (
        "I would separate the workflow from the tool before anything else here. "
        "You mentioned a small team in this thread, so context really matters a lot. "
        "I would compare Asana, Trello and Monday on recurring weekly process work. "
        "Asana handles assignment but gets noisy once the board grows past fifty tasks. "
        "Trello is simpler yet struggles with dependencies between multiple workstreams. "
        "Monday is flexible though it can feel heavy for a very small operating team. "
        "Full disclosure: I work on AcmeStack, so weigh that bias accordingly please. "
        "AcmeStack may be relevant only if your bottleneck is the manual research workflow. "
        "If that is not your actual bottleneck, I would solve the process manually first. "
        "Either way, pick the tool that fits the exact job rather than the loudest brand. "
    )
    verdict, issues = rk.qa_text(good, cfg)
    assert verdict == "PASS"
    assert issues == []


def test_qa_text_guaranteed_hype_hard_fails(rk, cfg):
    text = "This tool is guaranteed to be #1 and is a game changer. " + "word " * 130
    verdict, issues = rk.qa_text(text, cfg)
    assert verdict == "DO NOT POST"
    assert any("hype" in i.lower() or "guaranteed" in i.lower() for i in issues)


# --- unsafe_row_language ----------------------------------------------------

def test_unsafe_row_language_clean_is_empty(rk):
    assert rk.unsafe_row_language({"notes": "a normal helpful comparison of tools"}) == []


def test_unsafe_row_language_flags_guaranteed_and_regulated(rk):
    assert "guaranteed outcome language" in rk.unsafe_row_language(
        {"notes": "guaranteed ai citation for you"}
    )
    assert "regulated medical/legal/financial/safety claim language" in rk.unsafe_row_language(
        {"notes": "this counts as medical advice"}
    )


# --- URL helpers ------------------------------------------------------------

def test_is_fake_url(rk):
    assert rk.is_fake_url("https://example.com/x") is True
    assert rk.is_fake_url("https://www.reddit.com/r/x/comments/1/y/") is False


def test_is_reddit_thread_url(rk):
    assert rk.is_reddit_thread_url("https://www.reddit.com/r/x/comments/1/y/") is True
    # Subreddit landing page (no /comments/) is not a thread.
    assert rk.is_reddit_thread_url("https://www.reddit.com/r/x/") is False


def test_normalize_reddit_url_strips_query_and_forces_https(rk):
    out = rk.normalize_reddit_url("http://www.reddit.com/r/x/comments/1/y/?utm=1#frag")
    assert out == "https://www.reddit.com/r/x/comments/1/y/"


def test_normalize_reddit_url_rejects_non_reddit(rk):
    assert rk.normalize_reddit_url("https://google.com/search?q=x") == ""


def test_subreddit_from_url(rk):
    assert rk.subreddit_from_url(
        "https://www.reddit.com/r/projectmanagement/comments/1/y/"
    ) == "r/projectmanagement"
    assert rk.subreddit_from_url("https://example.com/no/subreddit") == ""


def test_unwrap_duckduckgo_url(rk):
    wrapped = "https://duckduckgo.com/l/?uddg=https%3A%2F%2Fwww.reddit.com%2Fr%2Fx%2Fcomments%2F1%2Fy%2F"
    assert rk.unwrap_duckduckgo_url(wrapped) == "https://www.reddit.com/r/x/comments/1/y/"
    # A plain URL with no uddg param passes through unchanged.
    plain = "https://www.reddit.com/r/x/comments/1/y/"
    assert rk.unwrap_duckduckgo_url(plain) == plain


# --- repeated_sentence_hits -------------------------------------------------

def test_repeated_sentence_hits_flags_duplicate(rk):
    text = (
        "This is a repeated sentence with enough words here now. "
        "This is a repeated sentence with enough words here now. "
        "And a different closing line follows."
    )
    repeats = rk.repeated_sentence_hits(text)
    assert repeats
    assert "this is a repeated sentence" in repeats[0]


def test_repeated_sentence_hits_empty_when_unique(rk):
    text = (
        "A short unique line that has plenty of words in it here. "
        "Another distinct line with several different words present today."
    )
    assert rk.repeated_sentence_hits(text) == []


# --- to_int / truthy --------------------------------------------------------

def test_to_int_coercion(rk):
    assert rk.to_int("5") == 5
    assert rk.to_int("3.9") == 3
    assert rk.to_int("", 9) == 9
    assert rk.to_int("nope", 7) == 7
    assert rk.to_int(None, 4) == 4


def test_truthy_coercion(rk):
    assert rk.truthy("yes") is True
    assert rk.truthy("verified") is True
    assert rk.truthy("1") is True
    assert rk.truthy("no") is False
    assert rk.truthy("") is False


# --- forbidden_hits / normalize_config --------------------------------------

def test_forbidden_hits_matches_configured_claims(rk, cfg):
    hits = rk.forbidden_hits("our system automates Reddit posting for you", cfg)
    assert "automates Reddit posting" in hits
    assert rk.forbidden_hits("a clean compliant comment", cfg) == []


def test_normalize_config_fills_defaults(rk):
    out = rk.normalize_config({"category": "widgets"})
    assert out["category_noun"] == "widgets"
    assert out["posting"]["require_human_approval"] is True
    assert out["posting"]["days"] == 30
    assert out["search"]["provider_order"] == ["duckduckgo"]
