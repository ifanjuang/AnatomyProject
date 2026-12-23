# Sharp2 Dev14.23.7G.1A — camera qualification

Base: `c85beac2408de802b57d267462d81be51e343811` (7G local-history bundle). This incremental candidate does not change transport, anatomy weighting, or densification. No new dependencies.

## Windows comparison

Use the existing Sharp2 environment, after applying this candidate. From the Sharp2 folder:

```powershell
.\qualify-7g.ps1 -Manifest .\QUALIFY_7G1_CASES.example.json -CompareLegacy -PerspectiveMaxPixels 1000000 -PerspectiveDetailPixels 3000000
```

The manifest compares SubjectA with DP2 automatic focal (EXIF ignored) against the explicit 45 mm physical focal with 13 mm upright active sensor width, assuming the full sensor is used. It also runs SubjectB and the composite with focal metadata explicitly ignored. The composite has one explicit alternative path; no fuzzy search. Edit the manifest if the actual filename differs. Camera and image identity are logged. Each focal creates its own sealed reconstruction; never reuse an old DP2 depth with a different focal. Existing depth signatures change; caches from 7G must be recomputed with this candidate. EXIF orientation is retained. The centered scalar camera remains the model contract; a cropped image can have an off-center optical axis and a composite may not admit a single pinhole camera.

## SAPIENS diagnostic (optional)

The existing `sapiens_hf_export.py` produces a source-bound NPZ from an exact processed RGB PNG and a separately provided foreground mask, in the reviewed pinned Transformers environment. Use the already verified axes and model revision from the installation. Do not copy a source artifact between reconstructions without checking its RGB digest and projection.

With the resulting NPZ, use the new read-only audit:

```powershell
python audit_pointmap_camera.py <raw_sapiens.npz> <job/cache/000000.png> --focal-px <processed_focal_px>
```

Use the same worker Python as the existing engine. The report fits an implicit camera on training tiles and evaluates on held-out tiles, even if the reference K fails reprojection admission. It reports `fx`, `fy`, `cx`, `cy` in processed integer-centre pixels. Its result is a model-dependent diagnostic, not camera truth or an automatic camera update. Global scaling of the pointmap cancels in X/Z and Y/Z, so no additional conversion of the predicted scale to a focal is applied without a separately verified model convention. No model is downloaded by the audit. The qualification launcher does not yet orchestrate SAPIENS inference or apply the fitted K.

## Findings from the supplied SubjectA reports

The global scale gate refuses 0.137176 max regional log error against 0.12. Regional transport is accepted transactionally at strength 0.5 but metric, independent view and publication flags remain false. The graph fallback changes 439256/1179648 rows; the largest regional correction is 0.012854 log units. The subject-conditioned flag is false and the solver has zero normal edges. The DP2 target is not an independent anatomical measurement. In the 17 virtual views, there is one suspicious interior loss pixel (left yaw 45 degrees); the reference already has 449334 low source mass pixels there. Right yaw 45 degrees has only about 55% of source-observed centres in frame. These diagnostics measure relative changes, not accuracy of the pre-existing relief. Do not increase density or relax the graph guard based on this evidence alone.

CPU tests do not establish Windows, CUDA, or model-inference quality. No remote repository changes or PLY publication.
