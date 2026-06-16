"""Brand-knowledge schema and loader for the autopilot brand-learning phase.

A `BrandKnowledge` record is the comment-quality fuel: the real, source-backed
material an operator (or finishing agent) needs to write a genuinely useful,
honest Reddit comment. It is authored once per brand (by the brand-learn
extraction flow or by hand) and stored as JSON at
`brands/<brand>/brand-knowledge.json`.

This is deliberately richer than the legacy `profile.json` the runner reads:
it carries evidence URLs on each differentiator, honest limitations, and
per-competitor where-we-win / where-we-lose detail. `scripts/brand-learn.py`
maps it down onto the legacy profile fields the runner already consumes.

Stdlib only. Importable.
"""
import json
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any


@dataclass
class BrandKnowledge:
    brand: str = ""
    website: str = ""
    category: str = ""
    positioning: str = ""
    icp: list[str] = field(default_factory=list)
    jobs_to_be_done: list[str] = field(default_factory=list)
    # differentiators: list of {claim, evidence_url}
    differentiators: list[dict[str, Any]] = field(default_factory=list)
    honest_limitations: list[str] = field(default_factory=list)
    pricing: str = ""
    # competitors: list of {name, positioning, where_we_win, where_we_lose}
    competitors: list[dict[str, Any]] = field(default_factory=list)
    voice_notes: str = ""
    approved_claims: list[str] = field(default_factory=list)
    forbidden_claims: list[str] = field(default_factory=list)
    disclosure_line: str = ""
    sources: list[str] = field(default_factory=list)

    _FIELDS = (
        "brand",
        "website",
        "category",
        "positioning",
        "icp",
        "jobs_to_be_done",
        "differentiators",
        "honest_limitations",
        "pricing",
        "competitors",
        "voice_notes",
        "approved_claims",
        "forbidden_claims",
        "disclosure_line",
        "sources",
    )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "BrandKnowledge":
        d = d or {}
        return cls(**{k: d[k] for k in cls._FIELDS if k in d})

    @classmethod
    def load(cls, path: str | Path) -> "BrandKnowledge":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls.from_dict(data)

    def save(self, path: str | Path) -> None:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(
            json.dumps(self.to_dict(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    def validate(self) -> list[str]:
        """Return human-readable issue strings. Empty list means clean."""
        issues: list[str] = []
        if not str(self.brand).strip():
            issues.append("missing brand")
        if not str(self.website).strip():
            issues.append("missing website")
        if not self.approved_claims:
            issues.append("empty approved_claims")
        if not str(self.disclosure_line).strip():
            issues.append("empty disclosure_line")
        return issues
