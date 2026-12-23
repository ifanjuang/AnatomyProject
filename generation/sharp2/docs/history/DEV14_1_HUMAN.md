# Dev14.1 — Human depth pilot
Opt-in Enhanced still-image CLI. Existing pinned sharp_ext exr_grade injection is reused, not replaced. No SAPIENS inference adapter is bundled yet. Export SAPIENS camera-Z in metres and alpha onto the exact processed DP2 RGB grid (including crop, padding, EXIF and lens correction). Never resize a cropped pointmap blindly. Save NPZ keys depth, alpha, image_sha256 (SHA256 of processed cache PNG), convention (scalar string camera_z_m_aligned). Use a previous DP2 job and --resume-depth to reuse that exact image. Example:

```powershell
.\run.ps1 photo.jpg --quality enhanced --resume-depth Q:\previous_job --human-guidance Q:\human.npz --formats PLY,NPZ
```

Keep the original DP2 job for comparison. Guidance aligns median log depth to DP2 (does not establish absolute scale), adds bounded low-frequency residuals inside high-alpha valid pixels, preserves most DP2 detail, tapers at mask edges. Report in human/report.json; hybrid depth in human/000000.npz; enhanced cache hashes hybrid depth. Existing injection scale and collapse gates remain active. No independent normal gate, anatomical region grading, layer-specific composer changes, native SAPIENS worker, UI or GPU validation yet. Not suitable for video. This is a conservative pilot, not a validated Human HD release.
