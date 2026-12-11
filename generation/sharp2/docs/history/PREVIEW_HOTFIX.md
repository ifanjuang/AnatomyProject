# dev4 — source preview refresh

Patch for dev4 UX. Close LichtFeld before extracting into its existing Sharp2 directory. No dependency installation.

- Explicit interval update policy (150 ms), matching the v0.5.3 plugin documentation; on_update now returns the changed flag.
- Explicit model update request on starting and completing a source thumbnail, only on the UI thread.
- Loading status and a non-percent progress placeholder, plus manual Refresh preview retry (keeps calibration for the same source).
- Unique preview file per attempt; stale worker replies ignored. PNG existence check and host trace on success/error.
- This only changes the RGB source preview, not DP2 preview or native GS imports. Native RmlUI rendering not tested here. If the file exists but the image remains blank, investigate RmlUI texture URI loading and host logs before changing the inference environment.
