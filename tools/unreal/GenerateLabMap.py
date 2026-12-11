# Run inside Unreal Editor with PythonScriptPlugin and EditorScriptingUtilities enabled.
import unreal

MAP = "/Game/Maps/RendererLab"
levels = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
if unreal.EditorAssetLibrary.does_asset_exist(MAP):
    raise RuntimeError("RendererLab already exists; refusing to overwrite")
unreal.EditorAssetLibrary.make_directory("/Game/Maps")
if not levels.new_level(MAP):
    raise RuntimeError("Cannot create RendererLab")
cube = unreal.load_asset("/Engine/BasicShapes/Cube.Cube")
if not cube:
    raise RuntimeError("Engine calibration cube unavailable")

# Neutral emissive calibration material; no scene lighting.
asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
material = asset_tools.create_asset("M_LabUnlit", "/Game/Maps", unreal.Material, unreal.MaterialFactoryNew())
if not material:
    raise RuntimeError("Cannot create calibration material")
material.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
node = unreal.MaterialEditingLibrary.create_material_expression(material, unreal.MaterialExpressionConstant3Vector, -200, 0)
node.set_editor_property("constant", unreal.LinearColor(0.35, 0.35, 0.35, 1))
unreal.MaterialEditingLibrary.connect_material_property(node, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
unreal.MaterialEditingLibrary.recompile_material(material)
unreal.EditorAssetLibrary.save_loaded_asset(material)

def block(label, location, scale):
    actor = actors.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(*location))
    actor.set_actor_label(label)
    actor.static_mesh_component.set_static_mesh(cube)
    actor.static_mesh_component.set_material(0, material)
    actor.static_mesh_component.set_cast_shadow(False)
    actor.set_actor_scale3d(unreal.Vector(*scale))
    return actor

block("Floor_10m", (0, 0, -5), (10, 10, .1))
block("Calibration_1m", (200, -200, 50), (1, 1, 1))
block("Depth_occluder", (250, 150, 100), (.15, 1.5, 2))
for i in range(-5, 6):
    block("Grid_X_%d" % i, (i*100, 0, .5), (.015, 10, .01))
    block("Grid_Y_%d" % i, (0, i*100, .5), (10, .015, .01))
start = actors.spawn_actor_from_class(unreal.PlayerStart, unreal.Vector(-400, 0, 170))
start.set_actor_label("DesktopStart")
if not levels.save_current_level():
    raise RuntimeError("Cannot save RendererLab")
unreal.log("RendererLab saved: " + MAP)
