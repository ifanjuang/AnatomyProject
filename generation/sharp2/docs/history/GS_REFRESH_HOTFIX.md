# Sharp2 dev4 — GS preview refresh

Based on dev4 Focal Preview Fix. No dependency changes. Cumulative panel patch (includes previous focal/RGB preview corrections). Apply over dev4, with LichtFeld closed.

## Changes
- Use `scene.notify_changed()` after preview add/replace/remove: unlike `invalidate_cache()`, this requests viewport redraw in the LichtFeld v0.5.3 documented API. Compatibility fallback uses `invalidate_cache()` and UI redraw.
- Propagate depth worker completion through the retained panel's `on_update()` return value; explicitly request data-model update and UI redraw on preview completion.
- On RGB, lens and depth preview completion, schedule a callback with `lf.ui.schedule_on_ui_thread` where exposed. Workers do not manipulate the scene or RML directly. Ignore callbacks for an unmounted or replaced panel. Keep interval polling as fallback.
- Request UI redraw during active preview polling; no continuous scene regeneration.
- Log depth worker completion and native display before/after to `worker_logs/host-completion.log`.
- Final reconstruction auto-import remains disabled; the previous GS preview remains visible when editing focal settings.

API reference: https://github.com/MrNeRF/LichtFeld-Studio/blob/v0.5.3/docs/plugins/api-reference.md
UI stubs: https://github.com/MrNeRF/LichtFeld-Studio/blob/v0.5.3/src/python/stubs/lichtfeld/ui/__init__.pyi

## Validation
CPU and simulated host tests only. Check TEST_RESULTS.txt. Real native redraw and scheduler behavior still require a Windows/LichtFeld test.
