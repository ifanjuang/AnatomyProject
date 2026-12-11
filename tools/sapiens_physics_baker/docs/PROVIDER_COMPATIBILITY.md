# Provider compatibility and implementation rules

Verified against the public upstream repositories on 2026-11-30.

This file records provider contracts that the Human Asset Baker must not silently violate.

## Unreal Engine 5.9

Role:
- runtime/render/interaction host;
- controls the external baker;
- does not embed the heavyweight Python ML stacks.

Rules:
- keep ML providers outside the UE process;
- use the existing external-process bridge and explicit GPU release/restore handshake;
- stage external executables/assets explicitly when packaged;
- keep native runtime assets independent from Python/NumPy.

Coordinate conversion remains explicit at the UE boundary. Provider camera-space data is not reinterpreted implicitly.

## Sapiens2

Upstream:
- facebookresearch/sapiens2

Environment:
- Python >= 3.12;
- PyTorch >= 2.7;
- current released checkpoints use safetensors.

Roles:
- Pointmap XYZ;
- Matting;
- Segmentation;
- Normal;
- Pose 308.

Pointmap:
- returns per-pixel XYZ in camera space;
- official inference divides `pointmap / scale` to obtain metric Pointmap output;
- keep XYZ, not depth only;
- keep source mapping metadata because dense heads use different preprocess paths.

Normal:
- three-channel unit vector;
- camera coordinate space.

Pose:
- 308 keypoints;
- the first 70 are the MHR70 block used by SAM 3D Body;
- use Pose on demand for scale/structural fitting/Physics, not as an unconditional Appearance dependency.

Matting:
- 1B released head;
- alpha is foreground opacity, not a generic model-confidence value.

Sapiens2 Albedo publication status:
- the Sapiens2 paper explicitly post-trains and evaluates diffuse RGB albedo estimation in [0,1];
- the paper reports Sapiens2-0.4B/0.8B/1B/5B albedo results and shows a 1B 1024x768 example;
- the current public Sapiens2 Model Zoo does not expose an Albedo checkpoint/head;
- therefore the baker must not guess the unreleased task-head API.

Current provider rule:

    appearance.albedo.provider = auto

resolves to:

    verified Sapiens2 Albedo provider, when configured
        else
    Marigold V2 Albedo

The packed runtime contract is provider-neutral:

    render.albedo

with provider/color-space provenance stored in the .sapp manifest.


## Depth Pro 2

Upstream:
- apple-aiml-research/ml-depth-pro-2

Environment:
- Python >= 3.11;
- PyTorch >= 2.7.

Models:
- S;
- B;
- L;
- H+ (default official model).

Outputs:
- depth is camera Z in meters;
- focal length is in input pixels;
- image-center principal point may be used when the camera is otherwise uncalibrated.

Rules:
- preserve source/full resolution by default;
- do not resize merely to make batching convenient;
- use a user/calibrated focal length when available;
- otherwise retain provenance of EXIF/estimated focal.

Still images:
- unrelated images are inferred independently;
- a single model load can process many images.

Video:
- use the official video inference path rather than independent still inference;
- buffered default is designed for temporal consistency;
- one focal length is shared at video level;
- preserve window/overlap in cache signatures.

Role in this project:
- optional metric/depth expert for both Sapiens and ml-sharp;
- preferred metric/temporal anchor for video;
- does not replace the primary visual representation.

## ml-sharp

Upstream:
- apple-aiml-research/ml-sharp

Environment:
- official README recommends a Python 3.13 environment.

Native representation:
- metric 3D Gaussian Splats;
- absolute scale;
- OpenCV camera convention: X right, Y down, Z forward.

Official PLY contains:
- Gaussian means;
- Gaussian spatial scales;
- rotation;
- opacity;
- degree-0 spherical-harmonic color;
- camera intrinsics;
- image size;
- color-space metadata.

Color:
- internal Gaussian prediction is linearRGB;
- official PLY export converts color to sRGB for compatibility with public renderers.

Rules:
- keep native PLY/GS as the visual truth;
- do not permanently convert SHARP to mesh merely to unify code;
- derive an observed XYZ/depth surface only when scale/MHR/Physics needs one;
- when applying a global scale, scale both Gaussian positions and Gaussian spatial scales.

## Marigold V2

Upstream:
- huawei-bayerlab/marigold-v2

Environment:
- Python >= 3.10;
- separate environment due to pinned diffusion stack and GPU requirements.

Modalities are independent:
- Depth;
- Normals;
- Albedo.

Depth:
- affine-invariant log depth;
- unknown scale and shift;
- never use as the absolute metric anchor;
- align before using it as a geometry/detail expert.

Normals:
- camera-space unit surface normals;
- optional render-detail/confidence expert;
- never overwrite Nphys directly.

Albedo:
- released task target is defined in linear RGB [0,1];
- official scripts/infer.py explicitly requests sRGB output from FolderRGBAlbedoPrediction;
- our normalized output therefore records both training-target and actual inference-output color spaces.

Role:
- optional precomputed render/appearance layers;
- not required by default Unlit rendering.

## SAM 3D Body

Upstream:
- facebookresearch/sam-3d-body

Environment:
- dedicated Python 3.11 environment recommended by upstream setup;
- checkpoint access is gated;
- current implementation uses CUDA.

Role:
- single-image full-body MHR recovery;
- structural inference, not visual ground truth.

Prompts:
- accepts external bbox/mask;
- supports keypoint prompts;
- official MHR70 prompt is indices 0..69;
- therefore Sapiens Pose 308 first 70 can be reused directly.

Output:
- MHR parameters;
- shape parameters;
- scale parameters;
- full-body vertices/joints;
- camera information.

Rules:
- supplied Sapiens segmentation/mask avoids a redundant segmentation provider;
- use full-body structural output for hidden/out-of-frame support;
- do not replace observed Sapiens/SHARP geometry with the fitted body.

Official MHR-head construction confirms:
- 204 MHR model parameters;
- first 136 are translation/global/body pose parameters;
- final 68 are actual MHR scale parameters;
- MHR vertex/joint outputs are divided by 100 to meters;
- SAM then flips Y/Z signs for its camera convention.

This layout is the basis of the neutral-stature calculation used by Scale Lock.

## MHR

Upstream:
- facebookresearch/MHR

Environment:
- current package metadata (`pyproject.toml`) requires Python >= 3.12;
- the upstream README still says Python >= 3.11, but that is stale relative to the installable package metadata;
- current recommended pure-PyTorch API is `from mhr import MHR`;
- PyMomentum is optional for the main converted-asset path;
- if using PyMomentum via pip, current MHR requires pymomentum-core >= 0.1.115.

Capabilities:
- 45 identity coefficients;
- 204 model parameters;
- 72 expression parameters;
- LOD 0..6;
- differentiable PyTorch;
- skeleton, hierarchy and skinning available through converted assets.

Rules:
- prefer converted per-LOD assets for the Physics proxy;
- use MHR as structural representation;
- MHR fit can be computed before Physics when required for partial-body scale;
- reuse the same fit for Physics rather than recomputing.

Neutral stature:
- preserve fitted identity;
- preserve fitted MHR scale parameters 136:204;
- set translation/global/body pose 0:136 to neutral;
- evaluate MHR;
- measure MHR vertical Y extent after converting centimeters to meters;
- never infer stature by blindly using a cropped image bounding box.

## Canonical provider matrix

### Sapiens

Visual:
- Sapiens Pointmap + source RGB.

Metric:
- Sapiens learned metric Pointmap scale.

Optional:
- Depth Pro 2 for stronger metric/macro geometry.

### Sapiens + Depth Pro 2

Visual:
- Sapiens observed surface.

Structural XYZ:
- confidence-aware Sapiens/DP2 fusion.

Metric:
- Depth Pro 2 preferred automatic anchor;
- user height overrides when supplied.

### ml-sharp

Visual:
- native GS/PLY.

Metric:
- native SHARP metric scale.

Structural XYZ:
- not generated automatically without another depth/surface source.

Physics:
- requires Depth Pro 2 or Sapiens Pointmap auxiliary mode.

### ml-sharp + Depth Pro 2

Visual:
- native SHARP GS.

Structural XYZ:
- Depth Pro 2 camera-Z converted to XYZ.

Metric:
- cross-check SHARP and DP2;
- user height overrides when supplied.

This is the preferred ml-sharp configuration when Physics or MHR correspondence is required.

## Runtime rendering layers

Default:
- Unlit/source appearance.

Automatically precomputed from Sapiens segmentation:
- `render.sss_mask`: soft skin-probability mask for optional lit skin rendering;
- `render.specular_ue`: Unreal Specular-input prior;
- `render.skin_probability`: retained provenance/debug layer.

Conventions:
- SSS mask is a rendering weight/eligibility prior, not measured skin thickness or mean free path;
- Unreal documents Specular 0.5 as the common dielectric default (~4% reflectivity);
- the initial skin prior is 0.35, matching Epic's published measured skin value;
- Specular is not a shininess map: Roughness remains the independent control for highlight width;
- all of these layers are ignored by the default Unlit renderer and never feed Physics.

Optional precomputed layers:
- Albedo;
- Ndetail;
- Roughness;
- Specular/F0;
- SSS;
- Thickness;
- AO.

Keep:
- Ngeom;
- Nsapiens;
- Nphys;
- Ndetail.

Render-only layer changes never invalidate Physics.


## Genesis 9 Roughness contract

Roughness is provider-neutral at runtime:

    render.roughness

Provider priority:

    verified Genesis 9 transferred roughness
        else
    Sapiens semantic roughness prior

The Genesis 9 provider must output:
- a scalar linear roughness raster in [0,1];
- source-normalized UV alignment after Genesis9 -> MHR transfer;
- provenance metadata describing the Genesis material/UV set and transfer version.

Do not copy DAZ/Iray controls blindly into Unreal Roughness. A Genesis material can use multiple specular/coat lobes; the transfer stage must normalize those controls into the target Unreal material model.

The semantic fallback is intentionally conservative and is marked as heuristic/not measured. It exists so optional lit preview remains deterministic before the Genesis 9 canonical bridge is available.

Unlit/source rendering ignores roughness completely.
