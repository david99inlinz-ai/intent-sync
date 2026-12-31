"""Plan outgoing record changes from revision inventories, without touching either replica."""
import argparse
import json
import sys
from pathlib import Path

FIELDS = {"status", "scope", "baseline", "local", "peer", "intent"}


def validate(data):
    if not isinstance(data, dict) or set(data) != FIELDS:
        raise ValueError("expected exactly: " + ", ".join(sorted(FIELDS)))
    if data["status"] not in ("ready", "partial", "unavailable"):
        raise ValueError("invalid source status")
    if not isinstance(data["scope"], str) or not data["scope"].strip():
        raise ValueError("scope must be a nonempty string")
    for field in ("baseline", "local", "peer", "intent"):
        mapping = data[field]
        if not isinstance(mapping, dict) or any(
            not isinstance(value, str) or not value.strip()
            for pair in mapping.items() for value in pair
        ):
            raise ValueError(field + " must map nonempty record IDs to nonempty revision strings")


def plan(data):
    validate(data)
    base, local, peer, intent = (data[k] for k in ("baseline", "local", "peer", "intent"))
    status = data["status"]
    result = {"scope": data["scope"], "status": status,
              "publish": {}, "delete_if_revision": {}, "hold": {}, "in_sync": 0}
    if status != "ready":
        result["blocked"] = True
        return result
    result["blocked"] = False
    for key in sorted(base.keys() | local.keys() | peer.keys() | intent.keys()):
        before, here, there = base.get(key), local.get(key), peer.get(key)
        if key in intent:
            if here is not None:
                result["hold"][key] = "local_record_present"
            elif before != intent[key]:
                result["hold"][key] = "intent_not_for_baseline"
            elif there is None:
                result["in_sync"] += 1
            elif there != before:
                result["hold"][key] = "peer_changed_since_intent"
            else:
                result["delete_if_revision"][key] = before
        elif here == there:
            result["in_sync"] += 1
        elif here is None:
            result["hold"][key] = "missing_without_intent" if before else "peer_only"
        elif there == before:
            result["publish"][key] = {"expected": there, "revision": here}
        elif there is None:
            result["hold"][key] = "peer_removed"
        else:
            result["hold"][key] = "peer_changed" if here == before else "both_changed"
    return result


def unique(pairs):
    result = {}
    for key, val in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = val
    return result


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("manifest", help="one JSON manifest, or - to read standard input")
    args = cli.parse_args(argv)
    try:
        text = sys.stdin.buffer.read() if args.manifest == "-" else Path(args.manifest).read_bytes()
        result = plan(json.loads(text.decode("utf-8-sig"), object_pairs_hook=unique))
    except (OSError, ValueError, RecursionError) as exc:
        cli.exit(2, f"invalid inventory: {exc}\n")
    print(json.dumps(result, ensure_ascii=True, sort_keys=True, indent=2))
    return 3 if result["blocked"] or result["hold"] else 0


if __name__ == "__main__":
    sys.exit(main())
