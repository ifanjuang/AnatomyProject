# Rendering policy
Unlit is the reference mode. No scene lights, relighting, dynamic shadows, Lumen, auto exposure, bloom, motion blur, ambient occlusion or lens flare. Calibration meshes use emissive unlit materials.
Preserve SH degree and alpha compositing, depth and original scale. Unlit does not mean SH0.
Validate actual renderer injection stage, exposure, transfer functions and tone mapping against reference images; configuration alone does not establish color fidelity.
XR baseline: 100 Unreal units per meter, floor tracking origin, 72 Hz first qualification, 90 Hz next. No forced fit or rescale.
