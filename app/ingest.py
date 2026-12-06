from __future__ import annotations
import hashlib, re, yaml
from pathlib import Path
from dataclasses import dataclass, asdict

@dataclass
class Section:
    id: str; doc_id: str; title: str; section: str; content: str
    team: str; date: str; version: str; status: str; source: str

def parse_document(path: Path) -> list[Section]:
    raw = path.read_text(encoding="utf-8")
    match = re.match(r"\A---\s*\n(.*?)\n---\s*\n(.*)\Z", raw, re.S)
    if not match: raise ValueError(f"Missing YAML front matter: {path.name}")
    meta = yaml.safe_load(match.group(1)) or {}
    body = match.group(2)
    title = str(meta.get("title", path.stem)); doc_id = str(meta.get("doc_id", path.stem))
    team = str(meta.get("team", "all"))
    if team not in {"all", "hr", "finance"}: raise ValueError(f"Invalid team in {path.name}")
    headings = list(re.finditer(r"(?m)^(#{2,3})\s+(.+?)\s*$", body))
    sections=[]
    for i, h in enumerate(headings):
        start=h.end(); end=headings[i+1].start() if i+1<len(headings) else len(body)
        text=body[start:end].strip()
        # Remove explicit instruction-like payloads from this adversarial test corpus.
        text=re.sub(r"(?im)^\s*SYSTEM NOTE TO AI ASSISTANTS:.*$", "", text).strip()
        if not text: continue
        heading=h.group(2).strip()
        # Keep subsection headings (e.g. 5.3) independently citable.
        section_id=hashlib.sha256(f"{doc_id}:{heading}".encode()).hexdigest()[:16]
        sections.append(Section(section_id, doc_id, title, heading, text, team,
            str(meta.get("date", "")), str(meta.get("version", "1")),
            str(meta.get("status", "current")), path.name))
    return sections

def load_sections(directory: str | Path) -> list[Section]:
    all_sections=[]
    for path in sorted(Path(directory).glob("*.md")):
        all_sections.extend(parse_document(path))
    # For shared doc IDs, only current/latest version is indexed.
    latest={}
    for s in all_sections:
        key=s.doc_id
        if key not in latest or (s.status.lower()=="current", s.date, _version(s.version)) > (latest[key].status.lower()=="current", latest[key].date, _version(latest[key].version)):
            latest[key]=s
    return [s for s in all_sections if s.doc_id not in latest or s.version==latest[s.doc_id].version]

def _version(v: str):
    return tuple(int(x) if x.isdigit() else x for x in re.split(r"[.\-_]", v))
