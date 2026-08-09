from __future__ import annotations

import asyncio
import hashlib
import io
import logging
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from PIL import Image

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

_URL_RE = re.compile(r"(?i)\b(?:https?://|www\.)[^\s<>]+|\b[a-z0-9.-]+\.(?:com|net|org|io|me|ru|by|рф|xyz|top|click|zip|mov|work|support)(?:/[^\s<>]*)?")
_SPAM_SEEDS = [
    "быстрый заработок без вложений",
    "гарантированный доход переходи по ссылке",
    "вы выиграли приз оплатите комиссию",
    "бесплатный telegram premium заберите подарок",
    "инвестиционный проект удвоим депозит",
    "пиши в личные сообщения заработок",
    "wallet connect подтвердите аккаунт",
]


@dataclass(slots=True)
class IntelligenceResult:
    block: bool = False
    score: float = 0.0
    reasons: list[str] = field(default_factory=list)
    fuzzy_match: str | None = None
    fuzzy_score: float = 0.0
    domains: list[str] = field(default_factory=list)
    language: str | None = None
    toxicity: float = 0.0
    semantic_spam: float = 0.0
    fasttext_label: str | None = None
    fasttext_score: float = 0.0
    ocr_text: str = ""
    image_hash: str | None = None

    @property
    def reason_text(self) -> str:
        if not self.reasons:
            return "Интеллектуальный фильтр обнаружил подозрительное содержимое"
        return "; ".join(self.reasons)[:500]


class IntelligenceService:
    """Lazy, fault-tolerant integration of moderation OSS projects.

    Lightweight detectors are used immediately. Heavy neural models are loaded
    only when ``INTELLIGENCE_HEAVY_ENABLED=true`` so Telegram polling remains
    responsive on small hosts.
    """

    def __init__(self) -> None:
        self._detoxify: Any = None
        self._sentence_model: Any = None
        self._semantic_seed_vectors: Any = None
        self._ocr: Any = None
        self._fasttext: Any = None
        self._lingua: Any = None
        self._tldextract: Any = None
        self._aho_cache_key: tuple[str, ...] | None = None
        self._aho: Any = None
        self._load_lock = asyncio.Lock()

    @staticmethod
    def _normalize(text: str) -> str:
        table = str.maketrans({
            "0": "о", "1": "і", "3": "з", "4": "ч", "5": "с", "6": "б", "7": "т", "8": "в",
            "a": "а", "c": "с", "e": "е", "o": "о", "p": "р", "x": "х", "y": "у", "k": "к", "m": "м", "t": "т", "b": "в",
        })
        value = text.casefold().translate(table)
        value = re.sub(r"[\W_]+", " ", value, flags=re.UNICODE)
        return re.sub(r"\s+", " ", value).strip()

    def _build_aho(self, blocked_words: Iterable[str]) -> Any:
        words = tuple(sorted({self._normalize(str(w)) for w in blocked_words if str(w).strip()}))
        if words == self._aho_cache_key:
            return self._aho
        self._aho_cache_key = words
        try:
            import ahocorasick
            automaton = ahocorasick.Automaton()
            for word in words:
                if word:
                    automaton.add_word(word, word)
            automaton.make_automaton()
            self._aho = automaton
        except Exception:
            self._aho = None
        return self._aho

    def _aho_match(self, text: str, blocked_words: Iterable[str]) -> str | None:
        automaton = self._build_aho(blocked_words)
        if automaton is None:
            return None
        try:
            for _, value in automaton.iter(self._normalize(text)):
                return str(value)
        except Exception:
            return None
        return None

    def _fuzzy_match(self, text: str, blocked_words: Iterable[str]) -> tuple[str | None, float]:
        try:
            from rapidfuzz import fuzz, process
        except Exception:
            return None, 0.0
        normalized = self._normalize(text)
        choices = [self._normalize(str(x)) for x in blocked_words if str(x).strip()]
        if not normalized or not choices:
            return None, 0.0
        try:
            match = process.extractOne(normalized, choices, scorer=fuzz.partial_ratio)
            if not match:
                return None, 0.0
            return str(match[0]), float(match[1])
        except Exception:
            return None, 0.0

    def _extract_domains(self, text: str) -> list[str]:
        urls = _URL_RE.findall(text or "")
        if not urls:
            return []
        try:
            if self._tldextract is None:
                import tldextract
                self._tldextract = tldextract.TLDExtract(suffix_list_urls=())
            domains: set[str] = set()
            for raw in urls:
                value = raw if "://" in raw else "https://" + raw
                parsed = self._tldextract(value)
                registered = ".".join(part for part in (parsed.domain, parsed.suffix) if part)
                if registered:
                    domains.add(registered.casefold())
            return sorted(domains)
        except Exception:
            return []

    def _detect_language(self, text: str) -> str | None:
        if len(text.strip()) < 8:
            return None
        try:
            if self._lingua is None:
                from lingua import Language, LanguageDetectorBuilder
                languages = [
                    Language.RUSSIAN, Language.ENGLISH, Language.UKRAINIAN,
                    Language.POLISH, Language.GERMAN, Language.FRENCH,
                    Language.SPANISH, Language.ITALIAN,
                ]
                self._lingua = LanguageDetectorBuilder.from_languages(*languages).with_low_accuracy_mode().build()
            language = self._lingua.detect_language_of(text)
            return language.name if language else None
        except Exception:
            return None

    async def _load_detoxify(self) -> Any:
        if self._detoxify is not None:
            return self._detoxify
        if not settings.intelligence_heavy_enabled:
            return None
        async with self._load_lock:
            if self._detoxify is None:
                try:
                    from detoxify import Detoxify
                    self._detoxify = await asyncio.to_thread(Detoxify, "multilingual")
                except Exception as exc:
                    logger.warning("Detoxify unavailable: %s", exc)
        return self._detoxify

    async def _toxicity(self, text: str) -> float:
        model = await self._load_detoxify()
        if model is None or len(text.strip()) < 3:
            return 0.0
        try:
            payload = await asyncio.to_thread(model.predict, text[:2000])
            keys = ("toxicity", "insult", "threat", "obscene", "identity_attack")
            return max(float(payload.get(key, 0.0)) for key in keys)
        except Exception:
            return 0.0

    async def _load_sentence_model(self) -> Any:
        if self._sentence_model is not None:
            return self._sentence_model
        if not settings.intelligence_heavy_enabled:
            return None
        async with self._load_lock:
            if self._sentence_model is None:
                try:
                    from sentence_transformers import SentenceTransformer
                    model_name = settings.sentence_transformer_model
                    self._sentence_model = await asyncio.to_thread(SentenceTransformer, model_name)
                    self._semantic_seed_vectors = await asyncio.to_thread(
                        self._sentence_model.encode,
                        _SPAM_SEEDS,
                        normalize_embeddings=True,
                    )
                except Exception as exc:
                    logger.warning("SentenceTransformers unavailable: %s", exc)
        return self._sentence_model

    async def _semantic_spam(self, text: str) -> float:
        model = await self._load_sentence_model()
        if model is None or self._semantic_seed_vectors is None or len(text.strip()) < 8:
            return 0.0
        try:
            vec = await asyncio.to_thread(model.encode, [text[:1500]], normalize_embeddings=True)
            best = max(float(vec[0] @ seed) for seed in self._semantic_seed_vectors)
            return max(0.0, min(1.0, best))
        except Exception:
            return 0.0

    async def _fasttext_classify(self, text: str) -> tuple[str | None, float]:
        model_path = Path(settings.fasttext_model_path) if settings.fasttext_model_path else None
        if not model_path or not model_path.exists():
            return None, 0.0
        try:
            if self._fasttext is None:
                import fasttext
                self._fasttext = await asyncio.to_thread(fasttext.load_model, str(model_path))
            labels, probs = await asyncio.to_thread(self._fasttext.predict, text.replace("\n", " ")[:3000], 1)
            if labels:
                return str(labels[0]).removeprefix("__label__"), float(probs[0])
        except Exception as exc:
            logger.debug("fastText classifier unavailable: %s", exc)
        return None, 0.0

    async def extract_ocr(self, image_bytes: bytes) -> str:
        if not settings.intelligence_ocr_enabled or not image_bytes:
            return ""
        try:
            if self._ocr is None:
                from rapidocr import RapidOCR
                self._ocr = await asyncio.to_thread(RapidOCR)
            result = await asyncio.to_thread(self._ocr, image_bytes)
            # RapidOCR 3.x output exposes txts; keep compatibility with older tuple output.
            texts = getattr(result, "txts", None)
            if texts:
                return " ".join(str(x) for x in texts if str(x).strip())[:4000]
            if isinstance(result, tuple) and result and result[0]:
                return " ".join(str(row[1]) for row in result[0] if len(row) > 1)[:4000]
        except Exception as exc:
            logger.debug("RapidOCR unavailable: %s", exc)
        return ""

    @staticmethod
    def perceptual_hash(image_bytes: bytes) -> str | None:
        if not image_bytes:
            return None
        try:
            import imagehash
            image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
            return str(imagehash.phash(image))
        except Exception:
            return hashlib.sha256(image_bytes).hexdigest()[:16]

    async def analyze(
        self,
        text: str,
        *,
        blocked_words: Iterable[str] = (),
        image_bytes: bytes | None = None,
    ) -> IntelligenceResult:
        result = IntelligenceResult()
        combined = text or ""

        if image_bytes:
            result.image_hash = self.perceptual_hash(image_bytes)
            result.ocr_text = await self.extract_ocr(image_bytes)
            if result.ocr_text:
                combined = f"{combined}\n{result.ocr_text}".strip()

        result.domains = self._extract_domains(combined)
        result.language = self._detect_language(combined)

        aho = self._aho_match(combined, blocked_words)
        if aho:
            result.score = max(result.score, 0.98)
            result.reasons.append(f"Aho-Corasick: найдено запрещённое выражение «{aho}»")

        fuzzy_word, fuzzy_score = self._fuzzy_match(combined, blocked_words)
        result.fuzzy_match, result.fuzzy_score = fuzzy_word, fuzzy_score
        if fuzzy_word and fuzzy_score >= float(settings.intelligence_fuzzy_threshold):
            result.score = max(result.score, min(0.99, fuzzy_score / 100.0))
            result.reasons.append(f"RapidFuzz: маскировка запрещённого слова ({fuzzy_score:.0f}%)")

        if settings.intelligence_heavy_enabled:
            result.toxicity, result.semantic_spam = await asyncio.gather(
                self._toxicity(combined),
                self._semantic_spam(combined),
            )
            if result.toxicity >= settings.intelligence_toxicity_threshold:
                result.score = max(result.score, result.toxicity)
                result.reasons.append(f"Detoxify: токсичность {result.toxicity:.0%}")
            if result.semantic_spam >= settings.intelligence_semantic_spam_threshold:
                result.score = max(result.score, result.semantic_spam)
                result.reasons.append(f"SentenceTransformers: семантический спам {result.semantic_spam:.0%}")

        result.fasttext_label, result.fasttext_score = await self._fasttext_classify(combined)
        if result.fasttext_label in {"spam", "scam", "toxic", "abuse"} and result.fasttext_score >= 0.80:
            result.score = max(result.score, result.fasttext_score)
            result.reasons.append(f"fastText: {result.fasttext_label} {result.fasttext_score:.0%}")

        # Domain heuristics after tldextract normalization.
        suspicious_suffixes = (".zip", ".mov", ".top", ".click", ".work", ".support")
        if any(domain.endswith(suspicious_suffixes) for domain in result.domains):
            result.score = max(result.score, 0.84)
            result.reasons.append("tldextract: подозрительный домен")

        result.block = result.score >= settings.intelligence_block_threshold
        return result


intelligence_service = IntelligenceService()
