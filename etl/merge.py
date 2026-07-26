import csv
import json
import logging
from pathlib import Path

from shared.normalize import normalize_fb_handle, normalize_name, normalize_phone

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

BASE = Path(__file__).resolve().parent.parent
SCRAPED_FILE = BASE / "data" / "processed" / "scraped.jsonl"
NAMES_FILE = BASE / "data" / "raw" / "sample-websites-company-names.csv"
MERGED_FILE = BASE / "data" / "processed" / "merged.jsonl"


def load_scraped():
    records = {}
    with open(SCRAPED_FILE) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            entry = json.loads(line)
            key = entry["domain"].lower()
            if key in records:
                logger.warning("Duplicate domain in scraped data: %s (keeping first)", key)
                continue
            records[key] = entry
    return records


def load_names():
    records = {}
    with open(NAMES_FILE, newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            key = row["domain"].lower()
            if key in records:
                logger.warning("Duplicate domain in names CSV: %s (keeping first)", key)
                continue
            records[key] = row
    return records


def extract_fb_handle(url_list):
    for url in (url_list or []):
        handle = normalize_fb_handle(url)
        if handle:
            return handle
    return None


def extract_generic_handle(url_list):
    for url in (url_list or []):
        if url:
            return url.lower().rstrip("/")
    return None


def merge(scraped, names):
    all_domains = sorted(set(scraped.keys()) | set(names.keys()))
    merged = []

    scraped_only = set(scraped.keys()) - set(names.keys())
    names_only = set(names.keys()) - set(scraped.keys())
    if scraped_only:
        logger.warning("%d domains in scraped data but not in names CSV", len(scraped_only))
    if names_only:
        logger.warning("%d domains in names CSV but not in scraped data", len(names_only))

    for domain in all_domains:
        s = scraped.get(domain, {})
        n = names.get(domain, {})

        phones_normalized = []
        phones_raw = []
        for p in s.get("phones", []):
            raw = p.get("number", "")
            phones_raw.append(raw)
            normalized = normalize_phone(raw)
            if normalized:
                phones_normalized.append(normalized)

        raw_variants = n.get("company_all_available_names", "")
        if raw_variants:
            split_variants = [v.strip() for v in raw_variants.split("|") if v.strip()]
        else:
            split_variants = []

        normalized_variants = []
        seen = set()
        for v in split_variants:
            nv = normalize_name(v)
            if nv and nv not in seen:
                normalized_variants.append(nv)
                seen.add(nv)

        commercial = n.get("company_commercial_name", "")
        cn = normalize_name(commercial)
        if cn and cn not in seen:
            normalized_variants.append(cn)
            seen.add(cn)

        legal = n.get("company_legal_name", "")
        ln = normalize_name(legal)
        if ln and ln not in seen:
            normalized_variants.append(ln)

        doc = {
            "domain": domain,
            "commercial_name": commercial,
            "legal_name": legal,
            "name_variants": split_variants,
            "name_variants_normalized": normalized_variants,
            "name_blob_raw": raw_variants,
            "phones": phones_normalized,
            "phones_raw": phones_raw,
            "socials": {
                "facebook_handle": extract_fb_handle(s.get("socials", {}).get("facebook")),
                "instagram_handle": extract_generic_handle(s.get("socials", {}).get("instagram")),
                "linkedin_handle": extract_generic_handle(s.get("socials", {}).get("linkedin")),
                "twitter_handle": extract_generic_handle(s.get("socials", {}).get("twitter")),
            },
            "address_raw": s.get("address_raw"),
            "crawl_status": s.get("status"),
            "crawl_timestamp": s.get("crawl_timestamp"),
        }
        merged.append(doc)

    return merged


def main():
    logger.info("Loading scraped data from %s", SCRAPED_FILE)
    scraped = load_scraped()
    logger.info("Loaded %d scraped entries", len(scraped))

    logger.info("Loading company names from %s", NAMES_FILE)
    names = load_names()
    logger.info("Loaded %d name entries", len(names))

    merged = merge(scraped, names)
    logger.info("Merged into %d documents", len(merged))

    with open(MERGED_FILE, "w") as f:
        for doc in merged:
            f.write(json.dumps(doc) + "\n")

    logger.info("Wrote %s (%d documents)", MERGED_FILE, len(merged))


if __name__ == "__main__":
    main()
