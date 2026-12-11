# Runtime regression fixtures

Run from the repository root:

    python tests/fixtures/generate_fixtures.py

Generated files are local test artifacts. The manifest describes the current Unity X-reflection policy, not a verified universal coordinate convention.

## Acceptance checks
- PLY SH0/1/2/3: exactly three splats, correct channel-major coefficient mapping; unused coefficients zero.
- Mixed CRLF PLY: same values as SH2 reference, extra uchar ignored without changing stride.
- SHARP-like PLY (`sharp_trailing_element.ply`): extra element after the vertex data is ignored; exactly three splats.
- Strict-parser rejections (`missing_f_dc.ply`, `nonempty_element_before_vertex.ply`): must fail without assigning a partial asset. These encode the current runtime policy, not a format requirement; revisit if real SHARP/LichtFeld files are refused.
- SPZ v2/v3: exactly three splats; compare position, scale, color, opacity and quaternion against official Niantic decoder. Compare rotations modulo quaternion sign; allow codec quantization error.
- SH reflection: evaluate original SH at direction d and reflected SH at (-dx,dy,dz); compare within numerical tolerance.
- Invalid fixtures: reject without assigning a partially loaded asset or corrupting current scene.
- Run desktop and Android separately, then check PCVR stereo and manipulation regression.

These fixtures do not yet constitute an automated Unity test runner. No Unity compilation or device test has been performed. Add reference-decoder comparisons and Unity EditMode/PlayMode assertions before release. UE5 may reuse generated data and expected source values independently.
