from __future__ import annotations

import re
import unicodedata
from typing import Optional

import phonenumbers
from phonenumbers import NumberParseException

STOPWORDS = {
    "inc", "llc", "ltd", "co", "corp", "corporation", "company", "pty",
    "holding", "holdings", "limited", "group", "services", "associates",
    "assoc", "usa", "llp", "plc", "gmbh", "the",
}

FB_BLOCKLIST = {
    "sharer", "share.php", "sharer.php", "intent/tweet", "plugins",
    "pages/create", "policy.php", "privacy", "tr", "dialog/", "profile.php",
    "pages",
}


def normalize_phone(raw: str) -> str | None:
    if not raw or not raw.strip():
        return None
    raw = raw.strip()
    try:
        parsed = phonenumbers.parse(raw, "US")
    except NumberParseException:
        digits = re.sub(r"\D", "", raw)
        candidate = ("+" + digits) if len(digits) > 10 else digits
        try:
            parsed = phonenumbers.parse(candidate, "US")
        except NumberParseException:
            return None
    if not phonenumbers.is_valid_number(parsed):
        return None
    return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)


def normalize_domain(raw: str) -> str | None:
    if not raw or not raw.strip():
        return None
    raw = raw.strip().lower()
    raw = re.sub(r"^https?://(https?/+)?", "", raw)
    raw = raw.split("/")[0].split("?")[0]
    raw = re.sub(r":\d+$", "", raw)
    if raw.startswith("www."):
        raw = raw[4:]
    return raw or None


def normalize_fb_handle(raw: str) -> str | None:
    if not raw or not raw.strip():
        return None
    raw = raw.strip().lower()
    raw = re.sub(r"^https?://(www\.|m\.|mobile\.)?(facebook|fb)\.com/", "", raw)
    raw = raw.split("?")[0].rstrip("/")
    raw = re.sub(r"-\d{6,}$", "", raw)
    if raw in FB_BLOCKLIST:
        return None
    return raw or None


def normalize_name(raw: str) -> str:
    if not raw or not raw.strip():
        return ""
    ascii_s = unicodedata.normalize("NFKD", raw).encode("ascii", "ignore").decode()
    tokens = re.sub(r"[^a-z0-9\s]", " ", ascii_s.lower()).split()
    return " ".join(t for t in tokens if t not in STOPWORDS)
