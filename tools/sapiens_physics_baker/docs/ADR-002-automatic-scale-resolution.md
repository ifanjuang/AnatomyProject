# ADR-002 — Scale is resolved before Physics

Status: Accepted  
Date: 2026-11-30

## Decision

Scale is resolved before Physics and becomes part of the accepted visual/Appearance state.

Physics never estimates an independent body scale.

The scale system is provider-independent and records:
- `meters_per_unit`;
- `status`: `metric`, `estimated` or `user_calibrated`;
- primary source;
- contributing sources;
- confidence;
- disagreement warnings;
- scale hash/provenance.

## User height

If the user enters a real body height, that value is authoritative.

Example:

    Known height = 1.78 m

If the reconstructed or fitted body measures `H_geometry` in current geometry units:

    scale_factor = 1.78 / H_geometry

The factor is applied before Physics.

For an observed full body, `H_geometry` can be measured directly from the reconstructed human geometry with pose/segmentation assistance.

For a partial body, the visible bounding-box height is not a valid proxy for full stature. Use the fitted structural body:

    visible observations
      + Sapiens Pose if needed
      + SAM 3D Body / MHR fit
      + user height
      -> global scale

The same scale transform must be applied consistently to:
- observed visual geometry;
- canonical observed surface;
- fitted MHR body;
- skeleton;
- later Physics structures.

Do not scale the visual and structural branches independently.

## Pose role

Sapiens Pose is not an absolute ruler.

It is invoked when useful for:
- identifying body landmarks;
- measuring a full-body stature more robustly;
- understanding which fraction of the body is visible;
- fitting/validating MHR for a partial body;
- stabilizing video/body measurements;
- validating other metric providers.

Pose may therefore run during the scale stage even if Physics is disabled.

If cached, the same Pose result is reused later by Physics.

## Structural fit role

SAM 3D Body -> MHR may be invoked before Physics when a partial body requires full-body interpretation for scale.

This does not mean Physics has started.

The result is a structural fit used for:
- stature;
- body proportions;
- observed-to-body correspondence;
- later optional Physics reuse.

## Automatic source hierarchy

Preferred scale evidence:

1. explicit known reference / user-entered body height;
2. Depth Pro 2 metric depth/camera;
3. ml-sharp metric scene scale;
4. Sapiens Pointmap learned metric scale;
5. SAM 3D Body / MHR anthropometric prior;
6. Sapiens Pose anthropometric prior.

Lower-priority priors validate stronger sources rather than averaging them blindly.

## Geometry modes

### Sapiens

Use:
- Sapiens Pointmap scale as an automatic estimate;
- Pose/segmentation as human validation;
- user height if supplied.

### Sapiens + Depth Pro 2

Preferred HQ Human metric path:

    Depth Pro 2 metric depth/camera  <- primary automatic metric anchor
    Sapiens Pointmap                <- human geometry expert
    Sapiens Pose/seg                <- body validation
    user height                     <- authoritative if supplied

### ml-sharp

ml-sharp native geometry remains visual truth.

Its declared metric scene scale can serve as an automatic scale source.

### ml-sharp + Depth Pro 2

Use both metric providers as cross-checks.

If disagreement exceeds the configured threshold:
- flag the asset;
- do not silently average away a large disagreement.

If user height is supplied, use it as final authority.

## Scale lock

Once accepted:

    SCALE LOCKED

The Appearance manifest records the scale.

Physics references the exact scale hash and Appearance hash.

Any change to:
- known height;
- primary scale source;
- geometry scale;
- structural fit affecting stature;

marks Physics stale.

## Physics consequences

Scale affects more than positions.

For scale factor `s`:

    length   ~ s
    area     ~ s^2
    volume   ~ s^3

If mass is density-derived:

    mass     ~ s^3

And inertia scales approximately as:

    inertia  ~ mass * length^2
             ~ s^5

Therefore changing body scale after Physics generation is not a harmless UE transform.

The Physics asset must be rebuilt or physically reparameterized.

## Height and weight are independent inputs

Height fixes spatial scale.

Weight controls mass.

Two people can have the same height and different mass.

Recommended profile:

    Height: 178 cm
    Weight: Auto / 75 kg

If weight is unknown:
- estimate from structural volume/density only as a prior;
- mark the result as estimated.

## Video

A video uses one locked subject scale for the clip.

Never independently rescale the person every frame.

Preferred process:

1. gather reliable metric observations;
2. reject occluded/extreme-pose frames;
3. derive one robust clip scale;
4. apply that scale consistently;
5. allow frame depth/shape variation without body growth/shrinkage.

Depth Pro 2 is the preferred automatic metric anchor for video.

## UI

Normal UI:

    Scale
    [ Auto ]

    Known person height
    [        ] cm

When height is entered:

    Scale: User calibrated
    Target height: 178.0 cm
    Measured/fitted height: ...
    Applied factor: ...
    Confidence: ...

For partial bodies, also show:

    Measurement:
    MHR-assisted partial-body scale

Advanced:
- source priority;
- disagreement threshold;
- video scale lock;
- allow/disallow anthropometric fallback.
