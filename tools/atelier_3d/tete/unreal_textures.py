"""A lancer DANS Unreal 5.8 ou plus (Tools > Execute Python Script), avec le plugin MetaHuman Character : range les textures d'une tete MetaHuman et les pose sur un personnage.
unreal_textures.py <dossier topologie/metahuman> [/Game/Dossier] [/Game/Chemin/Du/MetaHumanCharacter]
Sans personnage nomme, les textures sont seulement importees. Rien n'est envoye aux serveurs d'Epic."""
import sys
from pathlib import Path
import unreal

T = unreal.TextureCompressionSettings; G = unreal.TextureGroup
CARTES = {'albedo': ('Basecolor', T.TC_DEFAULT, G.TEXTUREGROUP_CHARACTER, True), 'mh_normal': ('Normal', T.TC_NORMALMAP, G.TEXTUREGROUP_CHARACTER_NORMAL_MAP, False), 'mh_cavity': ('Cavity', T.TC_MASKS, G.TEXTUREGROUP_CHARACTER_SPECULAR, False), 'mh_srmf': ('SRMF', T.TC_MASKS, G.TEXTUREGROUP_CHARACTER_SPECULAR, False), 'mh_scatter': ('Scatter', T.TC_MASKS, G.TEXTUREGROUP_CHARACTER_SPECULAR, False), 'mh_pores_normal': ('PoresNormal', T.TC_NORMALMAP, G.TEXTUREGROUP_CHARACTER_NORMAL_MAP, False), 'mh_pores_masque': ('PoresMask', T.TC_MASKS, G.TEXTUREGROUP_CHARACTER_SPECULAR, False)}


def importe(D, ou):
    R = {}
    for f, (nom, comp, groupe, srgb) in CARTES.items():
        p = Path(D) / f'{f}.png'
        if not p.is_file(): unreal.log_warning(f'absent : {p.name}'); continue
        t = unreal.AssetImportTask()
        for k, v in dict(filename=str(p), destination_path=ou, destination_name=f'T_Face_{nom}', automated=True, replace_existing=True, save=False).items(): t.set_editor_property(k, v)
        unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([t]); a = unreal.load_asset(f'{ou}/T_Face_{nom}')
        for k, v in dict(srgb=srgb, compression_settings=comp, lod_group=groupe).items(): a.set_editor_property(k, v)
        unreal.EditorAssetLibrary.save_loaded_asset(a); R[nom] = a
    return R


def pose(perso, R):
    s = unreal.get_editor_subsystem(unreal.MetaHumanCharacterEditorSubsystem); ouvert = s.is_object_added_for_editing(perso)
    if not ouvert and not s.try_add_object_to_edit(perso): raise RuntimeError('ce personnage ne s’ouvre pas')
    try:
        k = perso.get_editor_property('skin_settings').copy(); o = k.get_editor_property('texture_material_overrides'); x = o.get_editor_property('texture_overrides'); f = x.get_editor_property('face')
        for n, e in (('Basecolor', unreal.FaceTextureType.BASECOLOR), ('Normal', unreal.FaceTextureType.NORMAL), ('Cavity', unreal.FaceTextureType.CAVITY)):
            if n in R: f[e] = R[n]
        x.set_editor_property('face', f); o.set_editor_property('texture_overrides', x); o.set_editor_property('enable_texture_overrides', True); k.set_editor_property('texture_material_overrides', o); s.commit_skin_settings(perso, k)
    finally:
        if not ouvert: s.remove_object_to_edit(perso)
    unreal.EditorAssetLibrary.save_loaded_asset(perso)


def principal(a):
    R = importe(a[0], a[1] if len(a) > 1 else '/Game/Tete'); unreal.log(f'{len(R)} textures importees')
    if len(a) > 2:
        p = unreal.load_asset(a[2])
        if not isinstance(p, unreal.MetaHumanCharacter): raise ValueError('pas un MetaHumanCharacter : ' + a[2])
        pose(p, R); unreal.log('textures posees sur ' + a[2])
    return R


if __name__ == '__main__' and len(sys.argv) > 1: principal(sys.argv[1:])
