# Human Asset runtime containers in Unreal

The scientific NPZ caches stay outside Unreal runtime. UE reads two related native containers through the same validated parser.

## Appearance — `.sapp`

Magic:

    SAPP0001

Schema:

    humanasset.appearance.v1

May contain:
- `surface.vertices`
- `surface.faces`
- `surface.uv_source_top_left`
- macro/detail/semantic/confidence chunks
- references to native ml-sharp PLY geometry
- Scale Lock provenance
- optional Marigold render layers

For ml-sharp, the native PLY remains the preferred visual representation. The manifest records its path/hash and the uniform global scale that must be applied to Gaussian positions and spatial scales.

## Physics — `.sphys`

Magic:

    SPHYS001

Schema:

    sphysics.runtime.v1

Contains:
- MHR body/core/soft proxy data
- structural joints
- observed controller bindings
- barycentric MHR triangle bindings
- scale-locked observed surface
- alignment metadata

The Physics manifest references the exact Appearance asset SHA256 and Scale Lock.

## Shared binary layout

Both formats use:
- 64-byte fixed header;
- little-endian data;
- uncompressed C-order chunks;
- 64-byte chunk alignment;
- UTF-8 JSON manifest at the end of the file.

The existing `FSapiensPhysicsRuntimeAsset` class now acts as the shared validated container reader for source compatibility. `FSapiensAppearanceRuntimeAsset` is a semantic alias to the same parser.

The parser validates:
- magic/type;
- version;
- endian marker;
- file size;
- manifest bounds/schema;
- supported dtypes;
- duplicate names;
- chunk alignment/bounds;
- shape overflow;
- dtype x shape byte-size.

It exposes:
- container kind;
- schema;
- source path/hash;
- geometry engine;
- native geometry path;
- Scale Lock status/hash/factor;
- chunks;
- Physics joint names where present.

## Coordinate boundary

Baker camera convention:
- X right;
- Y down;
- Z forward;
- meters after Scale Lock.

Unreal convention:
- X forward;
- Y right;
- Z up;
- centimeters.

Current conversion:

    (X,Y,Z)_camera_m -> (Z, X, -Y)_UE_cm

Scale Lock is already consumed by the container data/manifest. UE must not independently invent a second body scale.


## UE 5.9 Appearance smoke test

The lab GameMode now accepts an Appearance asset directly.

### Sapiens Appearance

Launch with:

    -Appearance="X:/path/to/asset.sapp"

Expected path:
- the .sapp container is validated;
- surface.vertices/faces/uv are loaded;
- camera-space meters are converted once to UE centimeters:
  - (X,Y,Z) -> (Z,X,-Y) * 100;
- source RGB is sampled at source UV and written to DynamicMesh vertex colors;
- the engine VertexColorMaterial displays the result through Emissive Color;
- no scene light is required.

This is the default Photo/Unlit validation path.

### ml-sharp Appearance

Launch with the same argument:

    -Appearance="X:/path/to/mlsharp/asset.sapp"

Expected path:
- the .sapp references the native SHARP PLY;
- Guwinston imports that PLY using its own 3DGS meter->centimeter and axis conversion;
- the Human Asset Scale Lock is applied exactly once as a uniform post-import actor scale;
- no mesh conversion is used for the visual representation.

If the Guwinston plugin is unavailable and the .sapp contains an observed XYZ proxy (for example ml-sharp + DP2), the actor may display that proxy for diagnostics only. It must not be interpreted as the native visual output.

### Placement controls

The existing SplatLab manipulation path is reused:
- TryGetPlacement;
- ApplyPlacement;
- desktop manipulation;
- XR manipulation.

If both command-line arguments are present, `-Appearance` takes precedence over `-Splat`.

### Validation order

1. Confirm asset loads without errors.
2. Confirm orientation:
   - subject upright;
   - left/right not mirrored unexpectedly.
3. Confirm scale with a known-height asset.
4. Confirm Photo/Unlit color alignment on face/hands/silhouette.
5. For ml-sharp, confirm the same Scale Lock produces the expected physical size.
6. Only after these checks, enable Physics/Chaos-Flesh experiments.
