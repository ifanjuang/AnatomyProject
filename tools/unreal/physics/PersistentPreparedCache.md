# UE persistent prepared cache (V7, experimental)

Opt in on a patched Win64 build: `-AsyncPly -PlyDiskCacheMiB=4096`.
The cache is disabled by default; zero disables it. The budget is capped at
32 GiB. Storage defaults to the OS user-settings directory under
Splatviewer/SplatPreparedCache, outside the immutable packaged build.
Use `-PlyDiskCacheDir="Q:/GS_Cache"` to select an absolute SSD directory.
A pinned backend/schema/hash/engine-version namespace is appended; no files
are written beside the source PLY. Rebuild the patched renderer via the
existing preparation script; older patched builds safely omit the feature.

RAM hits remain first. On a foreground RAM miss, the dedicated preparation
worker hashes the full bounded source in 1 MiB blocks, looks up a content-addressed prepared
blob, verifies the embedded source key and BLAKE3-256 of the payload, and
decodes the pinned quantized streams with exact layout/count checks before
publication. On miss, the parser validates the same source digest on the
exact byte buffer it consumes; the existing size/time revision checks remain.
A cache write failure is nonfatal. No cache I/O or quantization on game/render
threads. Initial import waits for the optional worker write; measure this
tradeoff before enabling by default.

Entries use the existing packed representation, not a second lossy
compression pass. No UObject, pointer, allocator layout or raw C++ struct
is serialized. The key is independent of actor placement and source scale
(these are applied at presentation). Source PLYs are never modified.
Speculative neighbor preparation uses RAM only; it cannot evict disk entries.
This version is render-only; bindings/deformation continue through their
existing path. It preserves packed stream order exactly but does NOT store
packed-to-source mappings. A future mapping-aware cache must use a separate
schema and verify the binding/source lineage. Do not feed this cache to GASP.

Per-process serialized disk access, bounded source (512 MiB) and payload
(256 MiB), available RAM guard, private namespace, checksum, unique temporary
file and final rename. LRU uses cache-file modification time. The budget
applies to final entries on successful admission; a temporary file can exceed
it by one entry. Cross-process quotas, crash orphan cleanup, full engine-source
ABI verification and stronger publisher authentication are not implemented.
Uses UE Core FBlake3 rather than the platform SHA-256 fallback, which is not guaranteed on Win64. The build registry and physics sidecar SHA-256 contracts are unchanged.
No cache file is authoritative; corrupted or missing entries fall back to PLY.
Avoid concurrent viewer processes sharing this namespace until qualified.
RAM cache still uses path/size/timestamp; do not edit assets in place during
playback. Disk lookup hashes the source each time on RAM miss; I/O benefit
must be measured, not assumed. Namespace must be bumped for incompatible
loader, quantizer or packed-format changes.

Native tests: Splatviewer.Streaming.PersistentCache and
Splatviewer.Streaming.PreparedDiskCodec. CPU patch tests verify source
transformation only; native UE5.9, GPU upload and Quest timings remain
unqualified. GPU pages and stable Gaussian IDs are a separate increment.
