"""Claim-check: flag product/brand claims a comment makes that are not
traceable to the brand's approved_claims or differentiators.

This is the content-side guard for the autopilot pre-post gate. It is
deliberately conservative: it only flags a sentence when the brand is named
AND the sentence carries a claim verb AND the claimed content is not substring
supported by any approved_claim or differentiator. A neutral sentence with no
brand mention is left alone (the operator giving an honest comparison should
not trip this). Any forbidden_claims phrase present is always flagged.

`check(comment_text, knowledge) -> list[str]` of issue strings. Empty means
clean. Stdlib only. Importable.
"""
import re


# Verbs/phrases that signal a product *claim* being made (as opposed to a
# neutral mention). Kept tight so we favor not over-flagging.
CLAIM_VERBS = [
    "will rank",
    "ranks you",
    "rank you",
    "guarantee",
    "guarantees",
    "guaranteed",
    "dominate",
    "dominates",
    "automatically",
    "automates",
    "best",
    "#1",
    "number one",
    "instantly",
    "always",
    "every time",
    "gets you cited",
    "will get you",
    "outperforms",
    "beats every",
    "10x",
]

_STOPWORDS = {
    "the", "a", "an", "and", "or", "to", "of", "for", "in", "on", "is", "are",
    "it", "this", "that", "with", "you", "your", "i", "we", "they", "them",
    "if", "but", "so", "just", "would", "will", "can", "use", "using", "be",
    "which", "what", "who", "asking", "about", "honestly", "really",
}


def _as_dict(knowledge):
    if hasattr(knowledge, "to_dict"):
        return knowledge.to_dict()
    return dict(knowledge or {})


def _supported_text(knowledge):
    """Concatenated lowercase text of approved claims + differentiator claims."""
    parts = []
    parts.extend(str(c) for c in (knowledge.get("approved_claims") or []))
    for d in knowledge.get("differentiators") or []:
        if isinstance(d, dict):
            parts.append(str(d.get("claim", "")))
        else:
            parts.append(str(d))
    return " ".join(parts).lower()


def _split_sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def _content_words(sentence):
    words = re.findall(r"[a-z0-9#]+", sentence.lower())
    return [w for w in words if w not in _STOPWORDS and len(w) > 2]


def check(comment_text, knowledge):
    """Return a list of issue strings for unsupported or forbidden claims."""
    k = _as_dict(knowledge)
    issues = []
    text = comment_text or ""
    lower = text.lower()

    # Forbidden phrases: always flag, anywhere in the text.
    for phrase in k.get("forbidden_claims") or []:
        p = str(phrase).strip().lower()
        if p and p in lower:
            issues.append(f"Forbidden claim present: {phrase}")

    brand = str(k.get("brand", "")).strip().lower()
    if not brand:
        return issues

    supported = _supported_text(k)
    supported_words = set(_content_words(supported))

    for sentence in _split_sentences(text):
        slow = sentence.lower()
        if brand not in slow:
            continue
        if not any(verb in slow for verb in CLAIM_VERBS):
            continue
        # The sentence names the brand and makes a claim. Is its content
        # supported by an approved claim / differentiator? We treat it as
        # supported if a meaningful chunk of the sentence's content words
        # overlaps the supported text, OR an approved/differentiator phrase
        # appears as a substring of the sentence.
        if any(
            phrase and str(phrase).strip().lower() in slow
            for phrase in (k.get("approved_claims") or [])
        ):
            continue
        sentence_words = set(_content_words(sentence))
        sentence_words.discard(brand)
        claimful = sentence_words - {"best", "automatically"}
        if claimful and supported_words:
            overlap = claimful & supported_words
            # Supported if a solid majority of the claim's content is grounded.
            if len(overlap) >= max(2, (len(claimful) + 1) // 2):
                continue
        issues.append(
            f"Unsupported product claim about {k.get('brand')}: "
            f"\"{sentence[:120]}\" is not traceable to an approved claim or differentiator."
        )

    return issues
