# Spatial manipulation qualification
Status: source implemented; compilation and all tests NOT RUN.
Grip either controller to grab, both grips for translation/rotation/uniform scale.
Navigation uses existing thumbstick mappings; blocked while grabbing.
GrabPrecisionGain defaults to 1; editor-configurable 0.05–1. Adaptive rotation uses distance from hand to object origin, not measured Gaussian bounds. No extra prediction or inertia.
Run editor automation tests Splatviewer.XR after building UE 5.9. Test Quest 3 PCVR at 72 and 90 Hz: stationary jitter, fast motion, tracking loss, crossing hands, 360-degree rotation, scale limits, repeated imports, navigation arbitration. Verify stereo and GPU transform support separately.
Deferred: actual surface picking, measured scene radius, live precision binding, haptics, pose capture/replay, legacy Unity-style interaction mode. No Unity changes.
