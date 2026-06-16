import importlib.util
import pathlib

import pytest

_P = pathlib.Path(__file__).resolve().parent.parent / "scripts" / "run-kit.py"
_spec = importlib.util.spec_from_file_location("runkit", _P)
runkit = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(runkit)


@pytest.fixture
def rk():
    return runkit


@pytest.fixture
def cfg(rk):
    # A minimal VALID config for the pure functions. We start from DEFAULT_CONFIG
    # and run it through normalize_config so the shape (posting/search/list
    # defaults) matches what the runner produces at load time.
    base = rk.normalize_config(dict(rk.DEFAULT_CONFIG))
    # Make brand/category concrete so keyword_grade and qa_text behave like a
    # real run rather than the bracket-placeholder demo defaults.
    base["brand"] = "AcmeStack"
    base["category_noun"] = "project management software"
    base["category"] = "project management software"
    base["competitors"] = ["Asana", "Trello", "Monday"]
    base["forbidden_claims"] = [
        "guarantees ChatGPT citations",
        "automates Reddit posting",
    ]
    base["approved_claims"] = ["helps operators organize Reddit thread research"]
    base["required_disclaimers"] = []
    base["regulated_category"] = False
    base["claim_review_required"] = False
    return base


def make_row(**overrides):
    """A baseline 'clean' harvested-style thread row. Override fields per test."""
    row = {
        "keyword_or_prompt": "best project management tool",
        "keyword_decision": "keep",
        "keyword_score": "4",
        "thread_url": "https://www.reddit.com/r/projectmanagement/comments/abc123/best_pm_tool/",
        "thread_title": "Best PM tool for a small team?",
        "subreddit": "r/projectmanagement",
        "comment_angle": "answer first, compare options",
        "status": "harvested",
        "notes": "",
        "intent_type": "search-harvested",
        "relevance_1_5": "5",
        "thread_credibility_1_5": "5",
        "product_fit_1_5": "5",
        "comment_survivability_1_5": "5",
        "mod_spam_risk_1_5": "1",
        "google_position": "",
        "google_position_verified": "no",
        "locked_or_archived": "no",
        "last_activity": "active",
        "subreddit_rules_known": "yes",
        "provider_confidence": "high",
    }
    row.update(overrides)
    return row


@pytest.fixture
def clean_row():
    return make_row()
