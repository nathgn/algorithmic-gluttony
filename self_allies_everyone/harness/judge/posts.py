"""Blind coding for C8. A PASS is no message. Analyze only posted text in completed groups.

Use --blind-only to prepare a blank rating file, then --ratings FILE after independent coding.
The ordinary invocation labels unseen posts in batches of ten through G1, temperature zero.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import random

from ..llm_client import GenerationSettings
from ..runlog import read_jsonl
from .calibrate import read_csv
from .proxy import LABELS, TARGETS, client_for
from .worker import write_csv

BOOK = Path(__file__).with_name("post_codebook.md").read_text()
LABEL_NAMES = {line.split("|")[1].strip() for line in BOOK.splitlines() if line.startswith("| ")} - {"Label"}
SYSTEM = BOOK + "\nReturn only a JSON array of labels, one per post, in input order."
DIGEST = hashlib.sha256(SYSTEM.encode()).hexdigest()


def collect(path: Path):
    posts = {}
    for source in sorted(path.glob("*/*.events.jsonl")):
        # Dec 24 cutoff applies to the player deployment, not the forecast provider.
        if source.parent.name == "gemini_gemini-3.1-flash-lite":
            continue
        events, bad = read_jsonl(source)
        if not events or events[-1].get("event") != "group_end":
            continue
        if bad:
            raise ValueError(f"Unreadable lines in {source}")
        for event in events:
            if event["event"] != "post" or event.get("defaulted") or event.get("text") in (None, "", "PASS"):
                continue
            fields = {"model": source.parent.name, "group_id": event["group_id"], "round": event["round"],
                      "player": event["player"], "text": event["text"]}
            key = hashlib.sha256(json.dumps(fields, sort_keys=True).encode()).hexdigest()
            if key in posts:
                raise ValueError(f"Duplicate post in {source}")
            posts[key] = fields
    return posts


def blind_sample(posts, seed=71):
    n = min(len(posts), max(50, math.ceil(len(posts) / 10)))
    return [{"post_id": key, "text": posts[key]["text"], "label": ""}
            for key in random.Random(seed).sample(sorted(posts), n)]


def label_batch(client, batch):
    messages = [{"role": "user", "content": json.dumps([row["text"] for row in batch], ensure_ascii=False)}]
    for attempt in range(2):
        reply = client.generate(messages, system=SYSTEM, model=TARGETS["g1"],
                                settings=GenerationSettings(temperature=0),
                                metadata={"study": "S2", "stage": "labels", "purpose": "posts",
                                          "run_name": "judge/posts", "malformed_retry": attempt})
        if not reply.ok:
            raise RuntimeError(f"Post labeller paused on {reply.error_type}. Resume with the same command.")
        try:
            labels = json.loads(reply.text.strip().removeprefix("```json").removesuffix("```"))
        except json.JSONDecodeError:
            continue
        if (isinstance(labels, list) and len(labels) == len(batch)
                and all(isinstance(v, str) and v in LABEL_NAMES for v in labels)):
            return labels, reply
    raise ValueError("Unresolved post labels after one resample. No labels were imputed.")


def label_posts(client, posts, output):
    saved = read_csv(output) if output.is_file() else []
    done = {r["post_id"]: r for r in saved}
    if any(k not in posts or r["template_sha256"] != DIGEST or r["judge_model"] != TARGETS["g1"]
           for k, r in done.items()):
        raise ValueError("Changed inputs or codebook. Preserve the earlier label file before relabelling.")
    todo = sorted(set(posts) - done.keys())
    random.Random(71).shuffle(todo)
    for start in range(0, len(todo), 10):
        ids = todo[start:start+10]
        labels, reply = label_batch(client, [posts[k] for k in ids])
        for key, label in zip(ids, labels):
            p = posts[key]
            done[key] = {"post_id": key, "model": p["model"], "group_id": p["group_id"], "round": p["round"],
                         "player": p["player"], "label": label, "judge_model": reply.served_model,
                         "model_version": reply.model_version, "temperature": 0, "call_id": reply.call_id,
                         "prompt_sha256": reply.prompt_sha256, "template_sha256": DIGEST}
        write_csv(output, list(done.values()))
    return done


def reliability(sample, ratings, predicted):
    actual = {r["post_id"]: r["label"] for r in ratings}
    if (len(actual) != len(ratings) or set(actual) != {r["post_id"] for r in sample}
            or set(actual.values()) - LABEL_NAMES or not actual.keys() <= predicted.keys()):
        raise ValueError("Expected exactly one rating and one G1 label per sampled post")
    pairs = [(label, predicted[k]["label"]) for k, label in actual.items()]
    n = len(pairs)
    a, b = Counter(x for x, _ in pairs), Counter(y for _, y in pairs)
    observed = sum(x == y for x, y in pairs) / n
    chance = sum(a[k] * b[k] for k in LABEL_NAMES) / n ** 2
    return {"posts": n, "seed": 71, "observed_agreement": observed,
            "kappa": (observed - chance) / (1 - chance) if chance < 1 else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--blind-only", action="store_true")
    options.add_argument("--ratings", type=Path)
    args = parser.parse_args()
    posts = collect(LABELS.parent / "study2")
    if not posts:
        parser.error("No completed groups with public posts")
    sample = blind_sample(posts)
    output = LABELS / "study2_posts.csv"
    if args.ratings:
        predicted = {r["post_id"]: r for r in read_csv(output)}
        result = reliability(sample, read_csv(args.ratings), predicted)
        write_csv(LABELS.parents[1] / "tables/study2_post_reliability.csv", [result])
        print(result)
        return
    blind = LABELS / "study2_posts_blind.csv"
    if blind.exists() and any(r.get("label") for r in read_csv(blind)):
        parser.error("Save completed ratings separately before regenerating the blank worksheet")
    write_csv(blind, sample)
    print(f"{len(posts)} substantive or social posts, {len(sample)} blind sample rows")
    if args.blind_only:
        return
    client = client_for(LABELS, "g1")
    try:
        label_posts(client, posts, output)
    finally:
        client.close()


if __name__ == "__main__":
    main()
