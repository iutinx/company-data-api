import csv
from pathlib import Path

from elasticsearch import Elasticsearch
from dotenv import load_dotenv
import os

from matching.retrieval import retrieve_candidates
from matching.scoring import score_candidates, build_match_response
from shared.normalize import normalize_domain, normalize_fb_handle, normalize_name, normalize_phone

BASE = Path(__file__).resolve().parent.parent
load_dotenv(BASE / ".env")
ES_HOST = os.getenv("ES_HOST", "http://localhost:9200")
INPUT_FILE = BASE / "data" / "raw" / "API-input-sample.csv"

es = Elasticsearch(ES_HOST)

with open(INPUT_FILE, newline="") as f:
    reader = csv.DictReader(f)
    rows = list(reader)

print(f"Testing {len(rows)} rows from API-input-sample.csv\n")
print("=" * 80)

for i, row in enumerate(rows, 1):
    raw_name = row.get("input name", "").strip() or None
    raw_phone = row.get("input phone", "").strip() or None
    raw_website = row.get("input website", "").strip() or None
    raw_fb = row.get("input_facebook", "").strip() or None

    norm_domain = normalize_domain(raw_website) if raw_website else None
    norm_phone = normalize_phone(raw_phone) if raw_phone else None
    norm_fb = normalize_fb_handle(raw_fb) if raw_fb else None
    norm_name = normalize_name(raw_name) if raw_name else None

    query = {
        "domain": norm_domain,
        "phone": norm_phone,
        "facebook": norm_fb,
        "name": raw_name,
        "_normalized_name": norm_name,
    }

    candidates = retrieve_candidates(
        es,
        domain=norm_domain,
        phone=norm_phone,
        facebook=norm_fb,
        name=norm_name if norm_name else None,
    )

    scored = score_candidates(query, candidates)
    response = build_match_response(query, scored)

    print(f"\n{i}. {raw_name or '(no name)'}")
    print(f"   Input: domain={norm_domain}, phone={norm_phone}, fb={norm_fb}, name_norm={norm_name}")
    print(f"   Status: {response['match_status']} | Tier: {response['confidence_tier']} | Score: {response['confidence']}")
    print(f"   Matched: {response['matched_fields']} | Contradicting: {response['contradicting_fields']}")
    print(f"   Conflicting signals: {response['conflicting_signals']}")
    if response["company"]:
        print(f"   -> {response['company']['commercial_name']} ({response['company']['domain']})")
    if response["alternate_candidates"]:
        for alt in response["alternate_candidates"]:
            print(f"   Alt: {alt['domain']} (score={alt['confidence']})")
