# 9. Audit

**Status:** Not yet built.

**On the map:** piece 13 (Audit records). Question: WHERE. Pain 2. This is the piece the README marks as planned; request logs and signed receipts are what exist today.

## Where this fits
```
1 VMs -> 2 Domain -> 3 Repository -> 4 Vetting -> 5-6 Laptop -> [7-9 Follow-up]
```

```
 entry 1 -> entry 2 -> entry 3 -> latest fingerprint --> copied somewhere outside
   each entry includes the previous one's fingerprint, so edits show
```

## What you are building
Records that let someone who was not there check what happened.

## Questions an auditor asks
| Question | Answered by |
|---|---|
| Why was this package allowed? | The signed receipt (guide 4) |
| Who approved the exception, and when did it expire? | The decision ledger |
| Who had it when the flaw was published? | Inventory history (guide 7) |
| What were they told, and what did they do? | Notice and acknowledgement records (guide 8) |
| How do we know the records were not edited? | The hash chain below |

In software terms: an **append-only log**, like git history, where each commit depends on the one before.

## Step 1: Record every decision
Add an entry for each request, approval, rejection, exception, notice and administrator action. Record who, what, when and why.

## Step 2: Chain the entries
A **hash** is a short fingerprint of some data. Each entry's hash includes the one before:
```python
import hashlib, json

def entry_hash(previous_hash: str, record: dict) -> str:
    body = json.dumps(record, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256((previous_hash + body).encode()).hexdigest()
```
`sort_keys` and `separators` make the same record always produce the same text, and so the same hash. Changing an old record breaks every hash after it.

## Step 3: Anchor the latest hash elsewhere
Someone with full control could rebuild the whole chain. Copy the latest hash somewhere they do not control, such as an email to the auditor or a signed git tag. Then a rebuilt chain no longer matches.

This matters because administrators are the hardest people to control, and the records must hold up against them.

| Option | Verdict |
|---|---|
| **Hash chain plus outside anchor** | Simple and shows tampering. Good for the lab |
| Write-once storage | Stronger; belongs in the enterprise |
| Blockchain | Adds complexity and no useful property here |

## Step 4: Map to frameworks
Map each control to NIST SP 800-218 (secure development), 800-53 Rev 5 (security controls) and 800-161r1 (supply chain risk). A mapping is not a compliance claim.

## Check it worked
**Why:** an audit record is worth something only if it is complete and nobody can quietly change it. The tests try to break both.

| Test | Expected | Why it matters |
|---|---|---|
| **9-1** Trace one package from request to closure using only the records | Every step is there, with who and when | The test an auditor will actually run |
| **9-2** Find the decisions from [guide 4b](04b-prove-the-gate.md): the rejects, holds and the overridden one | All present, not just the approvals | A ledger of only successes cannot show that the gate ever refused anything |
| **9-3** Edit an old entry | Verification fails and names the entry | Tampering is detectable |
| **9-4** Delete an old entry | Verification fails | Removal is as dangerous as editing |
| **9-5** Rewrite the whole chain, then compare with the hash saved elsewhere (step 3) | Mismatch | Why the latest hash is stored outside the ledger |

Register: [tests.md](tests.md).
