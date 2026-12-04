"""English news analysis. Entity spans refer to the cleaned text returned in the report."""
import hashlib
import html
import json
import re
import unicodedata
from collections import defaultdict
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import spacy
from pydantic import AwareDatetime, BaseModel, Field, HttpUrl, field_validator

from .network import Network

RULES = json.loads(Path(__file__).with_name("data").joinpath("rules.json").read_bytes())
DURATION = re.compile(r"\b(?:\d+|one|two|three|four|five|six|seven|ten|several)[ -](?:hours?|days?|weeks?|months?)\b", re.I)
CLEAR = re.compile(r"\b(cancelled|canceled|called off|resolved|averted|ended|resumed|lifted)\b", re.I)
UNCERTAIN = re.compile(r"\b(may|might|could|possible|threatens?|planned|proposed|denied|no|not|prevent|unlikely|if|threat of)\b", re.I)
IRRELEVANT = re.compile(r"\b(baseball|bowling|football|strike price|air strike|airstrike|lightning strike)\b", re.I)


def clean(value):
    value = unicodedata.normalize("NFKC", html.unescape(value))
    return " ".join(re.sub(r"<[^>]{1,300}>", " ", value).split())


class Article(BaseModel):
    title: str = Field(min_length=4, max_length=600)
    text: str = Field(default="", max_length=16000)
    url: HttpUrl | None = None
    source: str = Field(default="Manual", min_length=1, max_length=160)
    observed_at: AwareDatetime | None = None
    event_at: AwareDatetime | None = None

    @field_validator("title", "text", "source", mode="before")
    @classmethod
    def normalize(cls, value):
        return clean(value) if isinstance(value, str) else value


@lru_cache(maxsize=4)
def pipeline(vocabulary):
    nlp = spacy.load("en_core_web_sm", disable=["lemmatizer"])
    ruler = nlp.add_pipe("entity_ruler", after="ner",
                         config={"phrase_matcher_attr": "LOWER", "overwrite_ents": True})
    patterns = list(vocabulary)
    patterns += [(p, "PORT") for p in RULES["ports"]]
    patterns += [(p, "INDUSTRY") for p in RULES["industries"]]
    patterns += [(p, "DISRUPTION") for words in RULES["categories"].values() for p in words]
    patterns += [(p, "SEVERITY") for p in RULES["severity"]]
    ruler.add_patterns([{"label": label, "pattern": term} for term, label in sorted(set(patterns))])
    return nlp


def score_sentence(sentence, state):
    if state != "active":
        return 0.0
    weights = RULES["weights"]
    score = weights["base"] + weights["matched"]
    if any(e.label_ == "SEVERITY" for e in sentence.ents):
        score += weights["severity"]
    if DURATION.search(sentence.text):
        score += weights["duration"]
    if re.search(r"\b(confirmed|underway|halted)\b", sentence.text, re.I):
        score += weights["confirmed"]
    return round(min(1.0, max(0.0, score)), 2)


def analyze(article: Article, graph: Network):
    aliases = defaultdict(set)
    terms = set()
    roles = {"Port": "PORT", "Supplier": "SUPPLIER", "Factory": "MANUFACTURER"}
    for f in graph.nodes:
        for term in [f.name, *f.aliases]:
            aliases[term.casefold()].add(f.id)
            terms.add((term, roles.get(f.kind, "ORG")))
        if f.country and f.country != "Undisclosed":
            terms.add((f.country, "COUNTRY"))
        if f.city and f.city != f.country:
            terms.add((f.city, "LOCATION"))
    terms.update((s, "REGION") for s in ["Europe", "North America", "Asia", "Southeast Asia"])
    text = article.title if not article.text else article.title.rstrip(".!?") + ". " + article.text
    doc = pipeline(tuple(sorted(terms)))(text)
    entities = [{"text": e.text, "label": e.label_, "start": e.start_char, "end": e.end_char}
                for e in doc.ents]
    durations = list(DURATION.finditer(text))
    entities.extend({"text": d.group(), "label": "DURATION", "start": d.start(), "end": d.end()}
                    for d in durations)
    duration_spans = {(d.start(), d.end()) for d in durations}
    entities = [e for e in entities if e['label'] != 'DATE' or (e['start'], e['end']) not in duration_spans]
    evidence = []
    matches = []
    unmatched = set()
    for sentence in doc.sents:
        words = sentence.text.casefold()
        categories = [cat for cat, phrases in RULES["categories"].items()
                      if any(re.search(r"\b" + re.escape(p) + r"\b", words) for p in phrases)]
        if IRRELEVANT.search(words):
            categories = []
        # Mixed event sentences need editorial review before facility-level attribution.
        facilities = [e for e in sentence.ents if e.label_ in {"PORT", "ORG", "SUPPLIER", "MANUFACTURER"}]
        for ent in sentence.ents:
            if ent.label_ in {"GPE", "LOC", "LOCATION", "PORT", "ORG", "SUPPLIER", "MANUFACTURER"} and not aliases.get(ent.text.casefold()):
                unmatched.add(ent.text)
        for cat in categories:
            state = "resolved" if CLEAR.search(words) else "active"
            if UNCERTAIN.search(words) or len(categories) > 1 or len(facilities) > 1:
                state = "review"
            if re.search(r"\b(last year|historical|recalled|retrospective)\b", words):
                state = "review"
            evidence.append({"category": cat, "state": state, "sentence": sentence.text})
            for ent in facilities:
                ids = sorted(aliases.get(ent.text.casefold(), []))
                if ids:
                    matches.append({"mention": ent.text, "node_id": ids[0] if len(ids) == 1 else None,
                                    "candidates": ids, "confidence": 1.0 if len(ids) == 1 else None,
                                    "state": state, "category": cat,
                                    "risk_score": score_sentence(sentence, state) if len(ids) == 1 else 0.0})
    now = datetime.now(UTC).isoformat()
    # A follow-up sentence can retract a headline without naming the facility again.
    if any(CLEAR.search(s.text) for s in doc.sents) and not any(m["state"] == "resolved" for m in matches):
        for m in matches:
            m.update(state="review", risk_score=0.0)
    score = max((m["risk_score"] for m in matches), default=0.0)
    identity = text.casefold()
    if article.event_at:
        identity += "|" + article.event_at.astimezone(UTC).isoformat()
    content_key = hashlib.sha256(identity.encode()).hexdigest()
    metadata = article.model_dump(mode="json")
    for key in ("observed_at", "event_at"):
        stamp = getattr(article, key)
        metadata[key] = stamp.astimezone(UTC).isoformat() if stamp else None
    url_key = None
    if article.url:
        url = urlsplit(str(article.url))
        params = sorted((k,v) for k,v in parse_qsl(url.query) if not k.lower().startswith("utm_") and k != "fbclid")
        canonical = urlunsplit((url.scheme, url.netloc.lower(), url.path, urlencode(params), ""))
        signature = sorted({(m["node_id"] or "", m["category"], m["state"]) for m in matches})
        url_key = hashlib.sha256(json.dumps([canonical, signature, score, metadata["event_at"]]).encode()).hexdigest()
    return {"id": content_key, "url_key": url_key, **metadata, "clean_text": text,
            "processed_at": now, "entities": entities, "matches": matches, "unmatched": sorted(unmatched),
            "evidence": evidence, "risk_score": round(min(1.0, score), 2),
            "relevant": bool(evidence), "score_method": "rule-based"}
