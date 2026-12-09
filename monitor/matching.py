"""Entity matching, normalisation, hashing and duplicate keys. Pure functions, no I/O."""
from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass, field

URL_RE = re.compile(r"https?://\S+")
NON_ALNUM_RE = re.compile(r"[^0-9a-z]+")

# Words that, directly after a bank alias, indicate a different legal entity (subsidiary).
SUBSIDIARY_MARKERS = [
    "leasing", "lizing", "asset management", "faktoring", "factoring", "insurance", "ubezpieczenia",
    "dom maklerski", "brokerage", "tfi", "investment fund", "pojistovna", "biztosito", "hypotecni banka",
    "jelzalogbank", "broker",
]
PROJECT_STOPWORDS = {"the", "a", "an", "of", "for", "and", "programme", "program", "project", "initiative", "phase"}


def fold(text: str) -> str:
    """NFKD, strip diacritics, casefold, replace non-alphanumerics with single spaces."""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.casefold().replace("ł", "l").replace("đ", "d").replace("ß", "ss")
    return NON_ALNUM_RE.sub(" ", text).strip()


def text_hash(text: str) -> str:
    """Hash of normalised text: NFKC, casefold, URLs and punctuation stripped, whitespace collapsed."""
    norm = fold(URL_RE.sub(" ", unicodedata.normalize("NFKC", text or "")))
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


QUOTE_MARKS_RE = re.compile(r"[\"'„”“‟«»‹›‘’‚]")


def norm_ws(text: str) -> str:
    """Normalisation for the verbatim quote check: NFKC, dashes unified, quotation marks ignored (models often swap
    quote styles), whitespace collapsed, casefolded. Words, order and diacritics must still match exactly."""
    text = unicodedata.normalize("NFKC", text or "").replace("–", "-").replace("—", "-")
    text = QUOTE_MARKS_RE.sub("", text)
    return re.sub(r"\s+", " ", text).strip().casefold()


@dataclass
class MatchResult:
    account_id: str | None
    state: str  # matched | unmatched | quarantined
    reason: str
    hits: list[str] = field(default_factory=list)


class AliasIndex:
    """Alias lookup over one portfolio only (fictional feeds can never resolve to real accounts)."""

    def __init__(self, accounts: list[dict]):
        self.ids = {a["id"] for a in accounts}
        self.names = {a["id"]: a["name"] for a in accounts}
        self.aliases: list[tuple[str, str]] = []
        for a in accounts:
            for alias in {a["name"], *a.get("aliases", [])}:
                f = fold(alias)
                if f:
                    self.aliases.append((f, a["id"]))
        # Longest aliases first so "x demo bank s a" is seen before "x demo bank".
        self.aliases.sort(key=lambda t: -len(t[0]))

    def match(self, text: str, metadata: dict | None = None, trusted_source: bool = False) -> MatchResult:
        metadata = metadata or {}
        trusted_id = metadata.get("buyer_account_id") or metadata.get("subject_account_id")
        if trusted_id and trusted_source:
            if trusted_id in self.ids:
                return MatchResult(trusted_id, "matched", "trusted account ID in source metadata", [trusted_id])
            return MatchResult(None, "quarantined", f"source metadata names unknown account ID {trusted_id}")

        hay = f" {fold(text)} "
        clean: set[str] = set()
        subsidiary: dict[str, str] = {}
        for alias_f, acc_id in self.aliases:
            needle = f" {alias_f} "
            start = 0
            while (pos := hay.find(needle, start)) != -1:
                after = hay[pos + len(needle): pos + len(needle) + 40]
                marker = next((m for m in SUBSIDIARY_MARKERS if after.startswith(m + " ") or after.startswith(m)), None)
                if marker:
                    subsidiary[acc_id] = marker
                else:
                    clean.add(acc_id)
                start = pos + 1
        if subsidiary:
            acc, marker = next(iter(subsidiary.items()))
            return MatchResult(None, "quarantined",
                               f"possible subsidiary of {self.names[acc]} ('{marker}'): verify acting entity",
                               sorted(set(subsidiary) | clean))
        if len(clean) == 1:
            acc = next(iter(clean))
            return MatchResult(acc, "matched", "unique alias match", [acc])
        if len(clean) > 1:
            return MatchResult(None, "quarantined", f"ambiguous: {len(clean)} accounts named", sorted(clean))
        return MatchResult(None, "unmatched", "no account named")


def metadata_dedupe_key(account_id: str | None, metadata: dict) -> str | None:
    ref = metadata.get("tender_ref") or metadata.get("project_ref")
    etype = metadata.get("event_type")
    if not (account_id and ref and etype):
        return None
    return f"{account_id}|{ref}|{etype}|{metadata.get('deadline') or '-'}"


def project_tokens(name: str | None) -> set[str]:
    return {t for t in fold(name or "").split() if t not in PROJECT_STOPWORDS}


def project_slug(account_id: str, name: str | None) -> str | None:
    toks = sorted(project_tokens(name))
    return f"{account_id}:{'-'.join(toks)}" if toks else None


def similar_projects(a: str | None, b: str | None, threshold: float = 0.5) -> bool:
    ta, tb = project_tokens(a), project_tokens(b)
    if not ta or not tb:
        return False
    return len(ta & tb) / len(ta | tb) >= threshold
