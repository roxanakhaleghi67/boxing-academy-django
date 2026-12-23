"""Zero-dependency RAG index (TF-IDF) over the academy's own content.

Everything is local: no vector service, no API key, no per-call cost. It indexes
the articles, documents, news, terms and tests that live in the database, and
returns the most relevant passages for a question.
"""
import math
import re
import time
from collections import Counter

_TOKEN = re.compile(r"[\w\u0600-\u06FF]+")


def _tokens(text):
    return [t.lower() for t in _TOKEN.findall(text or "") if len(t) > 1]


class RagIndex:
    def __init__(self):
        self.docs = []
        self.df = Counter()

    @property
    def size(self):
        return len(self.docs)

    def add(self, doc_id, title, text):
        toks = _tokens(f"{title} {text}")
        if not toks:
            return
        self.docs.append({"id": doc_id, "title": title, "text": (text or "").strip(), "tf": Counter(toks)})
        for t in set(toks):
            self.df[t] += 1

    def retrieve(self, query, k=4):
        q = _tokens(query)
        if not q or not self.docs:
            return []
        n = self.size
        scored = []
        for d in self.docs:
            s = 0.0
            for t in q:
                tf = d["tf"].get(t)
                if not tf:
                    continue
                idf = math.log((n + 1) / (self.df[t] + 1)) + 1
                s += (1 + math.log(tf)) * idf
            if s > 0:
                scored.append((s, d))
        scored.sort(key=lambda x: -x[0])
        return [d for _, d in scored[:k]]


_INDEX = None
_BUILT_AT = 0.0
_TTL = 60.0  # rebuild at most once a minute so admin edits show up


def build_index():
    from academy.models import Term, Test
    from content.models import Article, Document, NewsItem

    idx = RagIndex()
    for a in Article.objects.all():
        idx.add(f"article:{a.id}", a.title, f"{a.summary}\n{a.body}")
    for d in Document.objects.all():
        idx.add(f"doc:{d.id}", d.title, f"{d.description}\n{d.body}")
    for n in NewsItem.objects.all():
        idx.add(f"news:{n.id}", n.title, n.body)
    for t in Term.objects.all():
        idx.add(f"term:{t.id}", t.title, t.description)
    for t in Test.objects.all():
        idx.add(f"test:{t.id}", t.name,
                f"ترم {t.term.code}، واحد {t.unit}، شاخص بین‌المللی {t.intl_standard}، رکورد المپیک {t.olympic_record}")
    return idx


def get_index():
    global _INDEX, _BUILT_AT
    now = time.time()
    if _INDEX is None or now - _BUILT_AT > _TTL:
        try:
            _INDEX = build_index()
            _BUILT_AT = now
        except Exception:
            if _INDEX is None:
                _INDEX = RagIndex()
    return _INDEX
