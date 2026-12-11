# Sapiens Physics debug actor

`ASapiensPhysicsDebugActor` is the first runtime consumer of `asset.sphys`.

It intentionally does not simulate anything. Its purpose is to validate the baked structure before XPBD:

- cyan points/lines: structural MHR joints and collapsed physics hierarchy;
- blue points: complete low-LOD MHR body surface;
- optional purple points: virtual Core layer;
- green points: observed Sapiens body controllers;
- orange points: observed shell controllers (clothing/hair/shoes);
- white points: unclassified observed controllers.

The actor converts the Sapiens/OpenCV camera convention to Unreal:

```text
Sapiens X right   -> Unreal Y right
Sapiens Y down    -> Unreal -Z up
Sapiens Z forward -> Unreal X forward
meters            -> centimeters
```

The actor transform is applied after that conversion, so the complete baked person can be positioned/oriented normally in the UE world.

This diagnostic stage should be checked before enabling physics. Wrong scale, mirrored axes, misplaced joints, hand-to-torso bindings or shell/body mistakes are much easier to diagnose here than inside a solver.
