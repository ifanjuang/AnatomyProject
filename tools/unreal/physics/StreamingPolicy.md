# UE streaming policy

The game mode depends on ISplatStreamingRenderer rather than a concrete
Guwinston type. The current composition root still constructs Guwinston.
Alternative backends must implement the same game-thread preparation,
cache-only polling, publication, cancellation and ownership contract.
This is not a new renderer implementation.

With -AsyncPly -PrefetchNeighbors, after opening a new folder asset, inspect
up to sixteen neighboring folders in natural order, favoring the last
navigation direction. Queue at most two valid first frames. Run one bounded
worker only while idle, never during playback. Speculation fills spare
discretionary RAM cache without evicting valid demand entries on admission;
normal free-memory trimming and foreground LRU still apply. It never
publishes an actor or queues GPU uploads. A foreground request takes
priority: retain at most one deferred request, drain the existing worker,
discard if it targets another path, reuse cached output if it targets the
same path and admission succeeds. Playback cancels speculative work.
There is no synchronous wait in the game thread. Because the upstream
quantizer is not interruptible, the foreground request can still wait for
the current speculative decode to drain. This feature is opt-in.

The policy follows Enndee's neighbor preparation approach, with tighter
bounds and without whole-sequence RAM loading. The disk cache and paged
GPU residency remain separate future increments. DazaiStudio GSD random
access and GodotGS HLOD streaming are useful design references, not
imported dependencies. All source PLYs remain untouched.

Native regressions: Splatviewer.Streaming.NeighborPolicy and
Splatviewer.Streaming.PreparedPayloadCache. CPU CI does not compile
or execute the native tests. Actual responsiveness, memory overhead and
foreground cancellation behavior require later UE/Quest qualification.
