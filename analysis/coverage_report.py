import json
from collections import Counter
from pathlib import Path

SCRAPE_FILE = Path(__file__).resolve().parent.parent / "data" / "processed" / "scraped.jsonl"
PAGE_BUILDER_SUFFIXES = (".business.site", ".wordpress.com", ".weebly.com")


def is_page_builder(domain: str) -> bool:
    return domain.endswith(PAGE_BUILDER_SUFFIXES)


def load_entries():
    entries = []
    with open(SCRAPE_FILE) as f:
        for line in f:
            line = line.strip()
            if line:
                entries.append(json.loads(line))
    return entries


def report(entries):
    total = len(entries)
    successes = [
        e for e in entries
        if e.get("status") == "success" and e.get("error_detail") != "parked"
    ]
    failures = [e for e in entries if e not in successes]
    success_count = len(successes)

    print(f"{'=' * 60}")
    print("COVERAGE & FILL-RATE REPORT")
    print(f"{'=' * 60}")
    print(f"\nTotal domains: {total}")
    print(f"Successfully crawled: {success_count} ({success_count / total * 100:.1f}%)")
    print(f"Failed: {len(failures)} ({len(failures) / total * 100:.1f}%)")

    fail_reasons = Counter()
    for e in failures:
        reason = e.get("error_detail") or e.get("status") or "unknown"
        fail_reasons[reason] += 1
    print("\nFailure breakdown:")
    for reason, count in fail_reasons.most_common():
        pct_of_total = count / total * 100
        pct_of_fail = count / len(failures) * 100 if failures else 0
        print(f"  {reason}: {count} ({pct_of_fail:.1f}% of failures, {pct_of_total:.1f}% of total)")

    social_fields = ["facebook", "instagram", "linkedin", "twitter", "youtube"]
    print(f"\nFill rates (denominator = {success_count} successfully crawled):")

    phone_count = sum(1 for e in successes if e.get("phones"))
    print(f"  Phone:       {phone_count}/{success_count} ({phone_count / success_count * 100:.1f}%)")

    for field in social_fields:
        count = sum(1 for e in successes if e.get("socials", {}).get(field))
        print(f"  {field.capitalize():12s} {count}/{success_count} ({count / success_count * 100:.1f}%)")

    addr_count = sum(1 for e in successes if e.get("address_raw"))
    print(f"  Address:     {addr_count}/{success_count} ({addr_count / success_count * 100:.1f}%)")

    pb_entries = [e for e in entries if is_page_builder(e.get("domain", ""))]
    pb_success = [
        e for e in pb_entries
        if e.get("status") == "success" and e.get("error_detail") != "parked"
    ]
    if pb_entries:
        print(f"\nPage-builder segment ({len(pb_entries)} domains):")
        print(f"  Coverage: {len(pb_success)}/{len(pb_entries)} ({len(pb_success) / len(pb_entries) * 100:.1f}%)")
        pb_phone = sum(1 for e in pb_success if e.get("phones"))
        print(f"  Phone:    {pb_phone}/{len(pb_success)} ({pb_phone / len(pb_success) * 100:.1f}%)")
        for field in social_fields:
            count = sum(1 for e in pb_success if e.get("socials", {}).get(field))
            print(f"  {field.capitalize():12s} {count}/{len(pb_success)} ({count / len(pb_success) * 100:.1f}%)")


if __name__ == "__main__":
    entries = load_entries()
    report(entries)
