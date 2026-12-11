# Dev6 – generation stability diagnostic

Based on the cumulative dev6 auto-metadata archive. No dependency changes.

- UI analysis resolution defaults to 4 MP instead of native (0); the field is visible without Advanced. Explicit native selection is still possible. CLI defaults are unchanged and cache signatures retain the actual selected resolution.
- Generation and Resume no longer call hide_depth at startup. Existing preview stays visible; final auto-import remains disabled.
- Host log now records generation request, launch, PID and phase transitions; independent image depth jobs record source and inference dimensions.
- The original RGB is retained by the existing DP2 cache when downsampled. This patch does not implement full-resolution depth tiling, automatic VRAM budgeting, or full-resolution SHARP reconstruction.

The 27.94 GiB allocated / 31.60 GiB reserved figures reported by the user's native job exceed physical VRAM on a 24 GB card. This is consistent with Windows GPU memory oversubscription, but does not establish a native crash cause. The worker completed successfully. The 4 MP local CLI job also completed. Test the same image and settings inside LichtFeld and collect Windows application/system crash events if it closes again. A test with a NAS source is a separate variable.

98 CPU tests pass; the HD failure message in the test log is an intentional negative-path test. No Windows host or CUDA execution was performed for this patch.
