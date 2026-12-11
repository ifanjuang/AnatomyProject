# UE GPU streaming V8 — backend-independent residency ledger

This is the actual portable C++ policy intended for the UE adapter, compiled
and executed in the existing CPU regression workflow. No RHI resources,
allocation, uploads, async IO, LOD payloads or actual GPU residency are
implemented in this increment. Do not expose it as a working GPU feature.

An immutable asset-revision handle plus page ID identifies a page; it must
refer to the exact versioned manifest, never to an inferred correspondence.
A separate monotonic ticket identifies every reservation, upload, retirement,
and staged cut. Late callbacks cannot publish a new page or retire another
generation. A page is charged from reservation until acknowledged resource
release, including reserved, uploading and retiring states. Backend must
reserve actual aligned bytes including its relevant allocation overhead and
decline if it cannot honour the reservation. Other renderer allocations
remain outside the discretionary budget and must be budgeted separately.

A staged, externally validated exact-cover cut pins the current and target
pages. The previous cut remains visible until every target page is resident
with confirmed upload completion; one snapshot is committed for both eyes.
No silent partial publication. A target that cannot fit alongside the old
cut is rejected (unless already resident and committing a lower cut after
budget pressure). Speculation cannot consume capacity reserved for missing
target pages and never requests eviction. Demand evicts unpinned speculative
pages first, then LRU. Retirement does not return capacity until the backend
has waited for the last-use GPU fence of every referenced render snapshot
and actually released its allocation. A render-thread command fence alone
does not satisfy that contract. A failed submitted upload also requires a
real resource-release acknowledgement. There is no synchronous wait.

All ledger calls are serialized on the game thread. Render snapshots are
copied, not references into mutable state. Renderer still owns actual RHI
references and queues; the ledger cannot independently verify fences.
The caller supplies conservative page byte counts and must manage its
physical VRAM allowance, not merely the declared budget. A budget decrease
does not evict the active scene; it blocks new admission until safe retirement.
Cancellation of staged work removes target pins; pending uploads can drain
and be retired, never pretending their memory has already disappeared.

The cut must be validated against the existing deformation-aware LOD
exact-cover and source-lineage contracts. This class deliberately does not
choose LOD, merge splats, renumber source rows, or promise GASP compatibility.
Next: a versioned immutable page manifest with explicit packed-to-source
lineage, qualified photometric error and conservative deformed bounds; then
a real Guwinston RHI page allocator, upload/release fences, shared stereo
snapshot and RDG sort/compaction; then Quest/RTX qualification.

CPU test: python -m unittest discover -s tools/unreal/physics -p test_page_residency_cpp.py -v
