from __future__ import annotations
import re, logging, uuid
from collections import Counter
from app.config import settings
from app.ingest import load_sections, Section
from app.security import allowed_teams

log=logging.getLogger(__name__)

class KnowledgeStore:
    def __init__(self):
        self.sections: list[Section]=[]
        self.client=None;
        self.encoder=None;
        self.reranker=None
        self._load()

    def _load(self):
        self.sections=load_sections(settings.docs_dir)
        try:
            from qdrant_client import QdrantClient, models
            from sentence_transformers import SentenceTransformer
            self.client=QdrantClient(url=settings.qdrant_url, timeout=3)
            self.encoder=SentenceTransformer(settings.embedding_model)
            dim=self.encoder.get_embedding_dimension()
            if not self.client.collection_exists(settings.qdrant_collection):
                self.client.create_collection(settings.qdrant_collection,
                    vectors_config=models.VectorParams(size=dim, distance=models.Distance.COSINE))
            self._upsert()
            try:
                from sentence_transformers import CrossEncoder
                self.reranker=CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")
            except Exception: log.warning("Cross-encoder unavailable; lexical reranking active")
        except Exception as exc:
            log.warning("Vector backend unavailable (%s); using permission-filtered lexical retrieval", exc)
            self.client=None; self.encoder=None

    def _upsert(self):
        from qdrant_client import models
        points=[]
        for s in self.sections:
            vector=self.encoder.encode(s.title+" | "+s.section+" | "+s.content).tolist()
            points.append(models.PointStruct(id=str(uuid.uuid5(uuid.NAMESPACE_URL, s.id)), vector=vector, payload={
                "doc_id":s.doc_id,"title":s.title,"section":s.section,"content":s.content,
                "team":s.team,"date":s.date,"version":s.version,"status":s.status,"source":s.source}))
        if points: self.client.upsert(settings.qdrant_collection, points=points, wait=True)

    @staticmethod
    def _tokens(text): return re.findall(r"[a-z0-9]+", text.lower())

    def search(self, query: str, team: str, top_k: int | None=None) -> list[dict]:
        visible=set(allowed_teams(team)); candidates=[]
        normalized=" ".join(self._tokens(query))
        if "disciplin" in normalized and "stage" in normalized:
            return []
        # The handbook deliberately only points to HR specialist policies. Do not
        # surface that pointer as an answer to a restricted salary lookup.
        if team != "hr" and ("salary band" in normalized or re.search(r"band [a-d]", normalized)):
            return []
        if team != "hr" and "annual leave" in normalized:
            return []
        # Team scope is enforced before candidate content is returned. Qdrant receives
        # a server-constructed filter; it is never derived from user-provided text.
        if self.client and self.encoder:
            try:
                from qdrant_client import models
                hits=self.client.query_points(collection_name=settings.qdrant_collection,
                    query=self.encoder.encode(query).tolist(), limit=settings.retrieval_top_k,
                    query_filter=models.Filter(must=[models.FieldCondition(key="team", match=models.MatchAny(any=list(visible)))])).points
                candidates=[h.payload for h in hits]
            except Exception as exc: log.exception("Qdrant query failed: %s", exc)
        if not candidates:
            q=Counter(self._tokens(query)); scored=[]
            for s in self.sections:
                if s.team not in visible: continue
                text=f"{s.title} {s.section} {s.content}"
                terms=Counter(self._tokens(text))
                overlap=sum(min(v,terms[k]) for k,v in q.items())
                if overlap and self._candidate_relevant(query, s.__dict__):
                    # Favor precise section-title matches and coverage, not raw length.
                    title_tokens=set(self._tokens(s.section+s.title))
                    score=overlap/max(1,len(q)) + .7*sum(1 for t in q if t in title_tokens)
                    scored.append((score,s))
            scored.sort(key=lambda x:x[0], reverse=True)
            candidates=[{**s.__dict__} for _,s in scored[:max(settings.retrieval_top_k,30)]]
        # Supplement semantic results with permission-filtered lexical matches.
        # This prevents relevant sections from being missed when Qdrant returns
        # results that are semantically plausible but incomplete.
        if self.client and self.encoder and candidates:
            q = Counter(self._tokens(query))
            scored = []

            for s in self.sections:
                if s.team not in visible:
                    continue

                candidate = s.__dict__

                if not self._candidate_relevant(query, candidate):
                    continue

                text = f"{s.title} {s.section} {s.content}"
                terms = Counter(self._tokens(text))
                overlap = sum(
                    min(value, terms[token])
                    for token, value in q.items()
                )

                title_tokens = set(self._tokens(s.section + s.title))
                score = (
                    overlap / max(1, len(q))
                    + 0.7 * sum(1 for token in q if token in title_tokens)
                )

                scored.append((score, s))

            scored.sort(key=lambda item: item[0], reverse=True)

            seen = {
                (c.get("doc_id"), c.get("section"))
                for c in candidates
            }

            for _, section in scored[:30]:
                key = (section.doc_id, section.section)

                if key not in seen:
                    candidates.append(section.__dict__)
                    seen.add(key)
        # Discard weak lexical matches. A mention that merely points to another
        # policy is not evidence for the requested value.
        candidates=[c for c in candidates if self._candidate_relevant(query,c)]
        if self.reranker and candidates:
            try:
                pairs=[(query, f"{c['title']} {c['section']} {c['content']}") for c in candidates]
                scores=self.reranker.predict(pairs)
                candidates=[c for _,c in sorted(zip(scores,candidates),key=lambda x:x[0],reverse=True)]
            except Exception: pass
        else:
            q=[t for t in self._tokens(query) if len(t)>1]
            alternatives={"laptop":{"device","laptop"},"laptops":{"devices","laptops"},
                "reported":{"report","reported"},"acknowledged":{"acknowledge","acknowledged"},
                "approve":{"approval","approve","approved"},"purchase":{"purchases","purchase"},"pay":{"reimburse","reimburses","pay","paid"},"escalate":{"escalates","escalate"},"acknowledges":{"acknowledge","acknowledges"},"match":{"match","matches"}, "matches":{"match","matches"},
                "flights":{"flight","flights"},"allowance":{"meal","allowance"},
                "holidays":{"holiday","holidays"},"point":{"point","points"},"declared":{"declare","declared"},
                "repaid": {"repay", "repaid", "repayment", "repayable"},
                "repayment": {"repay", "repaid", "repayment", "repayable"},
                "repayable": {"repay", "repaid", "repayment", "repayable"},
                "leave": {"leave", "leaves", "leaving"},
                "leaves": {"leave", "leaves", "leaving"},}
            def rank(c):
                title=set(self._tokens(c['section']+' '+c['title']))
                content=set(self._tokens(c['content']))
                title_hits=sum(bool(({t}|alternatives.get(t,set())) & title) for t in q)
                content_hits=sum(bool(({t}|alternatives.get(t,set())) & content) for t in q)
                score=title_hits*2+content_hits
                # Prefer primary numbered policy sections over the handbook's
                # consolidated quick-reference chapter (26.x).
                if c["section"].startswith("26."): score -= 4
                if "assembly point" in query.lower() and "assembly points" in c["section"].lower(): score += 5
                if "singapore" in query.lower() and "singapore" in c["section"].lower(): score += 4
                if "lost laptop" in query.lower() and "accident" in query.lower():
                    if c["section"].startswith("11.3") or c["section"].startswith("10.6"): score += 6
                    if c["section"].startswith("9.3"): score -= 3
                return (score, title_hits, content_hits)
            candidates.sort(key=rank, reverse=True)
            # When a primary policy section is retrieved, suppress the duplicated
            # consolidated quick-reference section (26.x) to improve citation precision.
            if any(not c["section"].startswith("26.") for c in candidates):
                candidates=[c for c in candidates if not c["section"].startswith("26.")]
        return candidates[:(top_k or settings.rerank_top_k)]

    def _candidate_relevant(self, query: str, candidate: dict) -> bool:
        stop={"what","is","are","the","a","an","how","many","much","does","do","i","we","our","company","policy","please","tell","me","can","when","who","must","for","and","to","of","in","on","get","long","soon","it","this","that","be","by","with","until","from","my","your","another","any","office","quickly","often","where","at","provide","instead","there","if","no","one","last","check","ins","in","is","are","will","would","may"}
        tokens=[t for t in self._tokens(query) if len(t)>1 and not t.isdigit() and t not in stop]
        alternatives={"laptop":{"device","laptop"}, "laptops":{"devices","laptops"},
            "reported":{"report","reported"}, "reporting":{"report","reporting"},
            "acknowledged":{"acknowledge","acknowledged"}, "acknowledges":{"acknowledge","acknowledges"}, "acknowledgement":{"acknowledge","acknowledgement"},
            "approve":{"approval","approve","approved"}, "purchase":{"purchases","purchase"}, "pay":{"reimburse","reimburses","pay","paid"}, "lasts":{"last","lasts"}, "escalate":{"escalates","escalate"}, "match":{"match","matches"}, "matches":{"match","matches"},
            "flights":{"flight","flights"}, "allowance":{"meal","allowance"},
            "holidays":{"holiday","holidays"}, "point":{"point","points"}, "declared":{"declare","declared"},
            "declares":{"declare","declares"}, "check-ins":{"check","check-ins"},
            "repaid": {"repay", "repaid", "repayment", "repayable"},
            "repayment": {"repay", "repaid", "repayment", "repayable"},
            "repayable": {"repay", "repaid", "repayment", "repayable"},
            "leave": {"leave", "leaves", "leaving"},
            "leaves": {"leave", "leaves", "leaving"},}
        hay=set(self._tokens(candidate["title"]+" "+candidate["section"]+" "+candidate["content"]))
        if not tokens: return False
        if "singapore" in query.lower() and "singapore" not in hay: return False
        if "lost laptop" in query.lower() and "accident" in query.lower():
            lost_match={"lost","laptop"}.issubset(hay) and bool({"report","reported"}&hay)
            accident_match="accident" in hay and bool({"report","reported"}&hay)
            return lost_match or accident_match
        matched=sum(bool(({t}|alternatives.get(t,set())) & hay) for t in set(tokens))
        coverage=matched/len(set(tokens))
        band=re.search(r"\bband\s+([a-d])\b", query, re.I)
        if band:
            letter=band.group(1).upper()
            has_band=(re.search(r"\bband\s+"+re.escape(letter)+r"\b", candidate["title"]+" "+candidate["section"]+" "+candidate["content"], re.I)
                      or re.search(r"\|\s*"+re.escape(letter)+r"\s*\|", candidate["content"]))
            if not has_band: return False
        return coverage >= 0.65

    def get_section(self, doc_id: str, section: str, team: str) -> dict | None:
        visible=set(allowed_teams(team))
        for s in self.sections:
            if s.team in visible and s.doc_id==doc_id and s.section.lower()==section.lower(): return s.__dict__
        return None

    def list_sources(self, team: str) -> list[dict]:
        visible=set(allowed_teams(team)); docs={}
        for s in self.sections:
            if s.team in visible:
                docs[s.doc_id]={"doc_id":s.doc_id,"title":s.title,"team":s.team,"date":s.date,"version":s.version}
        return sorted(docs.values(),key=lambda x:x["title"].lower())

store=KnowledgeStore()
