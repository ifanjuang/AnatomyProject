# XR hands — Unreal Engine 5

Active development targets Unreal Engine 5 only. The previous cross-engine
experiment is preserved on archive/xr-hands-unity-ue; no changes to the
historical viewer are included in this PR. Python diagnostics remain independent
of the rendering engine.

This adds tracked hand snapshots and diagnostic visuals, not a finished
skinned hand asset or an enabled physical contact solver. Existing controller
grabbing and desktop behavior remain separate. No solver or splat motion is
driven by pinch in this phase.

## Shared contract

OpenXR XR_EXT_hand_tracking ordering: 26 joints per hand, with palm, wrist,
finger chains and fingertip spheres. 32 capsule segments plus five tip
spheres per fully valid hand (maximum 74 primitives for both hands).
Stable IDs 0..36 left, 100..136 right. No contact proxy is produced without
current valid position and radius. Missing joints suppress their own
primitives. Radius=max endpoint radius is conservative, not measured skin
shape. No per-finger radii are fabricated. Pinch uses 4 mm surface gap to
enter and 12 mm to exit; release on tracking loss.

Python reference uses right-handed Y-up meters. Unreal stores world-space
positions/radii in world units (typically cm). Explicit basis and placement
transforms must be supplied at the future solver boundary. Never send
engine coordinates directly to the mechanical solver. Python signed
distances and capsule IDs are the common offline reference.

## Unreal

Enable OpenXRHandTracking (project descriptor updated). The existing XR pawn
queries GetHandTrackingState for both hands in world coordinates after
locomotion. Tracked status is required, not just bValid. The new
GetTrackedHand accessor exposes current data for a future physics bridge.
Debug capsule/sphere visuals can be toggled with bShowHandProxies. They are
diagnostic draw calls, not production hand meshes; shipping builds may
disable debug drawing. The API exposes whole-hand tracking status, not
per-joint OpenXR validity flags, so native provider validation is still
needed. No UE 5.9 build has been executed.

## Next qualification

- Quest 3 PCVR: verify both hands are actually exposed by the active
  OpenXR runtime (Link/Air Link or another provider). Some runtimes
  expose controllers but not hand joints. Tracking-loss, re-acquisition,
  world origin, handedness, scale and movement must be tested.
- Add a proper visual hand mesh (rigged OpenXR hand, optional model
  supplied by runtime) independently of the physics capsules. Controller
  fallback may use animated hand poses but must be marked estimated;
  never invent optical joint data.
- Feed both hands to a common contact case with fixed-step interpolated
  kinematic capsule trajectories, swept bounds, capped speed,
  tracking-loss reset, and force-limited grasp. Compare NeDO, Newton
  and XPBD. Keep global manipulation and local deformation exclusive.
- Test local pressure, sliding, pinch, dual-hand interaction and release
  before enabling physics on real assets. Haptics only when a controller
  supports them. No claim of contact, pose, or render qualification yet.

CPU geometry reference:
    python -m unittest discover -s tools/unreal/physics -p test_xr_hand_proxy.py -v

## Phase 2 — offline pressure bridge

xr_hand_contact.py requires an explicit orthogonal basis (including reflection
for handedness), meters-per-unit scale and origin in mechanical meters. A
nonuniform scale is rejected. The caller must change the tracking epoch on
recenter, teleport or asset/placement discontinuity. A lost proxy disappears
immediately; newly acquired proxies need two consecutive valid samples.
Default engineering limits: 3 m/s combined endpoint/radius travel, 2 mm
maximum sampled travel and at most 32 substeps. Reject rather than teleport
an invalid primitive. This is bounded sampling, not continuous collision.

The first contact model is an explicit unilateral nodal penalty on rest
boundary tributary area. It selects the deepest proxy per hand per node to
avoid overlapping-capsule overcount; the two hands remain independent.
Pressure gradient 2e6 Pa/m, pressure cap 20 kPa, net nodal force cap 2 N
are synthetic diagnostic settings, not measured tissue safety limits.
Pinned or interior nodes receive no penalty. Undefined centerline normals
are flagged. No friction, adhesion, grasp, triangle-interior contact or CCD.

Run the synthetic press/release trajectory:

    python tools/unreal/physics/xr_press_fixture.py --out xr-press
    python -m unittest discover -s tools/unreal/physics -p test_xr_hand_contact.py -v

The fixture presses a sphere representing one fingertip into a 60 mm cube
with a fixed bottom, then withdraws it. Default 120 frames at 300 Hz; 4x4x4
cells, 384 tets. Reports contain sampled nodal penetration, displacement,
minimum J and mean absolute local volume drift. Completion is not runtime
qualification. A nodal penalty can miss contact between surface nodes and
cannot guarantee nonpenetration. This phase is an offline CPU reference,
not wired to live Unreal poses or the NeDO/Newton contact adapters.
Next: tracked frame capture/replay, analytic or triangle-based contact and
CCD, then force-limited local pinch and two-hand contact with common solver
qualification. Keep global manipulation separate from local physical contact.

## Phase 3 — capture and replay

`gs.xr_hand_capture.v1` is newline-delimited JSON: one header followed by
consecutive timestamped dual-hand frames. Every frame includes a monotonic
nanosecond timestamp, sequence, discontinuity epoch, and left/right records.
Each hand carries its source and 26 ordered joint slots; a joint may be null,
with independently nullable radius and orientation. Quaternion order xyzw.
All coordinates are right-handed Y-up meters. No radius or pose is fabricated.
Source values: optical, controller_estimated, runtime_unclassified, synthetic.
A source switch does not blend data. A gap above 100 ms or epoch change
produces no substep samples; consumers must reset contact history and must not
advance physics across that interval. A missing hand immediately disappears.
Capture-world trajectories require explicit placement conversion before replay;
asset-local captures reject double transforms. Moving asset placement requires
synchronized transform recording, not implemented in this version.

Native Unreal capture is described in Phase 4 below. No automatic recording or uploads.

    python -m unittest discover -s tools/unreal/physics -p test_xr_hand_capture.py -v

The Python read_capture/write_capture functions validate the schema and reject
missing records, duplicate JSON keys, nonfinite values, invalid poses and
nonmonotonic sequence/time. replay_intervals produces bounded capsule samples
with explicit reset and discarded-ID diagnostics, not fixed-frequency physics
or CCD. Synthetic tests do not establish native HMD recording correctness.

## Phase 4 — Unreal capture and Newton native pressure contact

Unreal: start opt-in capture with -vr -CaptureHands or StartHandCapture()
on the local pawn, stop with StopHandCapture() or EndPlay. Files live under
Saved/HandCaptures. Uses the shared JSONL contract, with UE world
centimeters converted via (Y,Z,-X)/WorldToMeters and quaternion vector
(-qy,-qz,qx). Both sides are marked runtime_unclassified. The writer marks
large pose jumps, long gaps, asset changes and placement manipulation as
discontinuities. Explicit MarkHandCaptureDiscontinuity is available for
other recenter/teleport operations. Per-joint validity is not exposed by
FXRHandTrackingState; native capture correctness still requires HMD testing.
No automatic recording or uploads. This synchronous writer is diagnostic.

Shared xr_press_case.py now provides both fixed-radius spheres and fixed
length capsules along local Z, identical node topology and load trajectory.
Conventional isotropic K=E/[3(1-2nu)] replaces the previous illustrative
40 kPa bulk modulus in the XPBD fixture. The reduced XPBD material/contact
law is still not constitutively identical to Newton. Re-run prior baselines.

    python tools/unreal/physics/xr_press_fixture.py --probe capsule --out xpbd-capsule
    python tools/unreal/physics/newton_xr_press.py --probe capsule --out newton-capsule

The new Newton 1.8.0 runner uses native ModelBuilder particles, tets, a
kinematic rigid probe and CollisionPipeline; external rigid motion is
prescribed in state_out while state_in retains its previous pose. See
https://newton-physics.github.io/newton/1.8.0/api/_generated/newton.ModelBuilder.html
and https://newton-physics.github.io/newton/1.8.0/api/_generated/newton.CollisionPipeline.html.
No explicit XPBD penalty force is injected. Contacts are refreshed at each
sample; capacity saturation aborts. The initial benchmark is frictionless,
DAT off, self-contact off; the one-way kinematic probe is not restrained
by contact. The solver uses particle-shape contacts, not full triangle CCD.
Candidate counts are not contact force measurements. CPU reference tests
exercise fixture and XPBD; Newton must still be executed on a real device.
Do not enable DAT blindly: Newton 1.8 rejects DAT in external rigid-solver
mode and does not truncate externally moved kinematic poses. A future
compliant dynamic hand proxy with solver-owned contact pipeline is needed
for joint truncation; capture replay must be resampled to fixed timesteps.
