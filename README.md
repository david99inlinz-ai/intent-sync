# Intent Sync

Plan one-way changes between two record inventories. A failed or incomplete read blocks every outgoing change. A successful empty read cannot turn missing records into delete requests. The planner requires evidence that a specific revision was deliberately removed, and checks it against both the local baseline and the peer.

Use this as a preflight step for exports, caches and offline-first tools. It only reads an explicitly supplied JSON manifest and prints a plan. It never accesses a browser profile, opens a database, contacts a server or changes a replica.

## Run

Use Python 3.9 or later. No packages are required.

```sh
python intent_sync.py example.json
python -B -m unittest -v
```

The example leaves page A on hold, permits a conditional deletion of page B at revision v4 and proposes updating page C from v1 to v2. The sample exits **3** because page A needs review. A manifest can also be piped to `python intent_sync.py -`.

## Manifest contract

All six fields are required. Duplicate keys and unknown fields fail validation. Supply data for a single scope.

| Field | Meaning |
| --- | --- |
| scope | Nonempty namespace shared by the four maps |
| status | Local read status, one of ready, partial or unavailable |
| baseline | Last acknowledged record IDs mapped to revision strings |
| local | Current record IDs mapped to revisions |
| peer | Fresh, complete destination inventory with the same revision identifiers |
| intent | IDs deliberately removed by the user, mapped to their expected baseline revisions |

Every map key and value must be a nonempty string. Use stable opaque IDs and revisions that change whenever a record changes. Never derive intent from a set difference. It must come from an independent, trusted action log. If the peer inventory is incomplete, defer the run.

- **publish** lists creates and edits with the expected peer revision. A null expectation means the key must still be absent.
- **delete_if_revision** only lists explicitly removed keys that are absent locally and unchanged at the peer.
- **hold** flags missing records, contradictory evidence, stale requests or concurrent changes.
- **blocked** prevents all actions when the source cannot confirm a complete read.

Exit 0 means that no records are on hold. Exit 3 means review is required. Exit 2 means an invalid manifest or invocation. A plan is a snapshot. A downstream writer must recheck the scope, the action journal and each precondition atomically at execution time. This package supplies no writer. For untrusted identifiers, review output locally before sharing.

## Library

```python
from intent_sync import plan

decision = plan({
    "scope": "notes",
    "status": "ready",
    "baseline": {"a": "rev1"},
    "local": {},
    "peer": {"a": "rev1"},
    "intent": {},
})
assert decision["hold"] == {"a": "missing_without_intent"}
assert not decision["delete_if_revision"]
```

## Why require intent?

[Ardia issue #18266](https://github.com/ardia-browser/ardia/issues/18266) reports that a failed history read can look like a valid empty snapshot. At [revision 2b65537](https://github.com/ardia-browser/ardia/blob/2b655377507fd0e07ef17890f6e0c15f6e419e22/crates/sync-merge/src/scope/extraction.rs#L63-L86), the deletion candidate selector accepts an optional list of explicit removals. The [history extractor](https://github.com/ardia-browser/ardia/blob/2b655377507fd0e07ef17890f6e0c15f6e419e22/crates/sync/src/adapters/history/extract.rs#L81-L122) can leave a missing record out of a full snapshot. [Upstream PR #19686](https://github.com/ardia-browser/ardia/pull/19686) addresses recovery and user intent inside that browser.

In an isolated Rust replay of the pinned selector with synthetic keys, the non-adoption path with 100,000 baseline keys and no local values returned 100,000 candidates when the optional list was absent, zero with an empty list, and one with a single removal. The harness substituted standard-library maps and prefix matching. It measured candidate selection only. No full browser sync or actual deletion was performed.

Intent Sync implements an independent, revision-aware policy in Python. It is not an Ardia client and does not read or repair Ardia profiles. No upstream source is bundled. [MIT license](LICENSE).
