from __future__ import annotations

import importlib.util

PROJECTS = [
    ("Detoxify", "detoxify"),
    ("RapidOCR", "rapidocr"),
    ("Sentence Transformers", "sentence_transformers"),
    ("RapidFuzz", "rapidfuzz"),
    ("pyahocorasick", "ahocorasick"),
    ("tldextract", "tldextract"),
    ("ImageHash", "imagehash"),
    ("fastText", "fasttext"),
    ("Lingua", "lingua"),
    ("Redis", "redis"),
    ("APScheduler", "apscheduler"),
    ("transitions", "transitions"),
    ("NetworkX", "networkx"),
    ("OpenSkill", "openskill"),
    ("Alembic", "alembic"),
    ("Tenacity", "tenacity"),
    ("Sentry SDK", "sentry_sdk"),
]


def integration_status() -> list[tuple[str, bool]]:
    return [(name, importlib.util.find_spec(module) is not None) for name, module in PROJECTS]


def integration_status_text() -> str:
    rows = integration_status()
    installed = sum(1 for _, ok in rows if ok)
    lines = [f"🧩 <b>OSS-интеграции AniGuard</b> — {installed}/{len(rows)}"]
    for name, ok in rows:
        lines.append(f"{'✅' if ok else '⚪'} {name}")
    return "\n".join(lines)
