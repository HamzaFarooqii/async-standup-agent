"""
End-to-end pipeline test using mock transcripts.
Run: python test_pipeline.py
"""
import os
import sys
import logging
sys.stdout.reconfigure(encoding='utf-8')

from dotenv import load_dotenv
load_dotenv()

logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
sys.path.insert(0, ".")

MOCK = [
    {
        "name": "Hamza",
        "id": "h1",
        "transcript": (
            "Yesterday I finished implementing the user authentication module and "
            "wrote unit tests for it. Today I plan to work on the payment gateway "
            "integration. I am blocked waiting for the API keys from the backend team."
        ),
    },
    {
        "name": "Abdul",
        "id": "a1",
        "transcript": (
            "I completed the database schema migration and the REST API endpoints "
            "for user management. Today I will be setting up the payment gateway API "
            "credentials and documentation. No blockers from my side."
        ),
    },
    {
        "name": "Sara",
        "id": "s1",
        "transcript": (
            "Yesterday I worked on the dashboard UI components and fixed the "
            "responsive layout issues. Today I want to integrate the API with the "
            "frontend but I am blocked because the backend auth endpoints are not "
            "returning the expected JWT token format."
        ),
    },
]


def run_test():
    from models.schemas import StandupUpdate
    from storage.store import save_update, save_digest
    from pipeline.extract import extract_structured_update
    from pipeline.detect_blockers import detect_blockers
    from pipeline.cluster import run_clustering_pipeline
    from pipeline.generate_digest import generate_digest

    print("\n" + "=" * 60)
    print("ASYNC STANDUP AGENT -- END-TO-END PIPELINE TEST")
    print("=" * 60)

    # Stage 3: Extraction
    print("\n[Stage 3] Extracting structured updates...")
    updates = []
    for m in MOCK:
        extracted = extract_structured_update(m["transcript"])
        update = StandupUpdate(
            member_name=m["name"],
            member_id=m["id"],
            transcript=m["transcript"],
            done=extracted["done"],
            today=extracted["today"],
            blockers=extracted["blockers"],
        )
        updates.append(update)
        save_update(update)
        done_preview = str(extracted["done"] or "")[:55]
        print(f"  OK {m['name']}: done='{done_preview}...'")

    # Stage 4: Blocker Detection
    print("\n[Stage 4] Detecting cross-team blockers...")
    links = detect_blockers(updates)
    if links:
        for b in links:
            print(f"  BLOCKER: {b.blocker_owner} -> {b.resolver_candidate} [{b.urgency}] conf={b.confidence:.0%}")
    else:
        print("  No cross-team blockers found.")

    # Stage 5: Clustering
    print("\n[Stage 5] Semantic clustering...")
    updates, clusters = run_clustering_pipeline(updates)
    for c in clusters:
        print(f"  CLUSTER '{c.theme}': {c.member_names}")

    # Stage 6: Digest
    print("\n[Stage 6] Generating team digest...")
    digest = generate_digest(updates, clusters, links)
    save_digest(digest)

    print("\n" + "=" * 60)
    print("GENERATED DIGEST:")
    print("=" * 60)
    print(digest.markdown_digest)
    print("\n" + "=" * 60)
    print("ALL PIPELINE STAGES PASSED!")
    print("=" * 60)


if __name__ == "__main__":
    run_test()
