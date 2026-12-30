# Dépôts par domaine et priorités d’essai

179 dépôts classés par usage principal. Le point de départ regroupe les 116 dépôts externes cités par URL GitHub dans [MOTEURS](../MOTEURS.md) et les notes Markdown de recherche au commit bd7abb8. Les autres liens viennent des discussions et de la recherche complémentaire. Un lien indique une piste, sans garantir disponibilité des poids, droits de distillation ou compatibilité. Les références sans dépôt identifié restent nommées dans le texte ou dans les fiches liées.

**P0** indique une dépendance à lever dans chaque fil de travail. **P1** indique une comparaison à engager quand le témoin est stable. La priorité concerne la question, pas tous les dépôts de la rubrique. Commencer par le premier essai décrit. Conserver le témoin si le gain disparaît sur les données réservées. Ne distiller qu’après vérification des droits sur le code, les poids, les données et les sorties.

Pour la reconstruction, suivre [REPRISE](../REPRISE.md) avec un essai graphique à la fois. Pour la mécanique, suivre les [sept cas FEM](FEM_UE5.md) et les [tolérances](SIMULATION_TOLERANCES.md). Voir aussi les [expériences ciblées](ATELIER_PISTES.md).

## P0 · Mesures et caméras

Résoudre les écarts de profil de 7 à 18° et le cas 28 mm. Comparer les poses GNM et Pixel3DMM à COLMAP sur une séquence rigide suffisamment texturée. Réserver une vue réelle et contrôler reprojection, silhouette et échelle. Évaluer hloc pour retrouver une caméra dans une scène déjà reconstruite.

[colmap/colmap](https://github.com/colmap/colmap) · [malteprinzler/match](https://github.com/malteprinzler/match) · [xucao-42/bilateral_normal_integration](https://github.com/xucao-42/bilateral_normal_integration) · [apple-aiml-research/ml-depth-pro-2](https://github.com/apple-aiml-research/ml-depth-pro-2) · [microsoft/MoGe](https://github.com/microsoft/MoGe) · [cvg/Hierarchical-Localization](https://github.com/cvg/Hierarchical-Localization) · [cvg/LightGlue](https://github.com/cvg/LightGlue) · [naver/dust3r](https://github.com/naver/dust3r) · [naver/mast3r](https://github.com/naver/mast3r) · [facebookresearch/vggt](https://github.com/facebookresearch/vggt) · [deepinsight/insightface](https://github.com/deepinsight/insightface) · [richzhang/PerceptualSimilarity](https://github.com/richzhang/PerceptualSimilarity) · [chaofengc/IQA-PyTorch](https://github.com/chaofengc/IQA-PyTorch)

## P0 · Ressemblance et expression

Comparer GNM actuel à PhotoHuman puis PhotoPose, qui en dérive. Changer séparément ajustement, lumière et plis. À caméra et expression identiques, mesurer les écarts régionaux en rendu argile puis le score d’identité sur un vrai profil réservé. Garder les asymétries observées.

[google/GNM](https://github.com/google/GNM) · [SimonGiebenhain/pixel3dmm](https://github.com/SimonGiebenhain/pixel3dmm) · [Zielon/MICA](https://github.com/Zielon/MICA) · [LinzhouLi/RealDenseFace](https://github.com/LinzhouLi/RealDenseFace) · [kocasariumut/FaceAnything](https://github.com/kocasariumut/FaceAnything) · [grignarder/vggtface](https://github.com/grignarder/vggtface) · [humansensinglab/MVCHead](https://github.com/humansensinglab/MVCHead) · [ant-research/UIKA](https://github.com/ant-research/UIKA) · [NandaIda/photopose](https://github.com/NandaIda/photopose) · [super3/photohuman](https://github.com/super3/photohuman) · [yfeng95/DECA](https://github.com/yfeng95/DECA) · [radekd91/emoca](https://github.com/radekd91/emoca) · [radekd91/inferno](https://github.com/radekd91/inferno)

## P0 · Orbite et vidéo générée

Reproduire H3, ORB360 et CrossView à ±30° avec guides et graine fixes, puis le témoin horizontal à 6 000 pas. Contrôler le dos et les doubles visages avant ±45° ou ±60°. Comparer ensuite ControlNet Depth et Turbo Fusion. Différer MAGI-2 pour son coût et Ideogram 4.6 en attente des poids.

[SandAI-org/MAGI-2](https://github.com/SandAI-org/MAGI-2) · [comfyanonymous/ComfyUI](https://github.com/comfyanonymous/ComfyUI)

## P0 · Reconstruction 3D et splats

Comparer InfiniSplat v3 et WorldMirror 2/3 sur les mêmes prises réelles, puis ajouter les vues inventées avec pondération. Vérifier la stabilité temporelle des profondeurs et le relief de profil avant densification. Tester instantgs-vk séparément. Distinguer dB sur images générées et fidélité sur photos cachées.

[zju3dv/InfiniSplat](https://github.com/zju3dv/InfiniSplat) · [nerfstudio-project/gsplat](https://github.com/nerfstudio-project/gsplat) · [apple-aiml-research/ml-sharp](https://github.com/apple-aiml-research/ml-sharp) · [Wang-pengfei/WorldMirror-3](https://github.com/Wang-pengfei/WorldMirror-3) · [bf2harven/Sample-and-Fuse](https://github.com/bf2harven/Sample-and-Fuse) · [boschresearch/GaussianMerging](https://github.com/boschresearch/GaussianMerging) · [autonomousvision/mip-splatting](https://github.com/autonomousvision/mip-splatting) · [hbb1/2d-gaussian-splatting](https://github.com/hbb1/2d-gaussian-splatting) · [MarcelRogge/occlusion-aware-3dgs](https://github.com/MarcelRogge/occlusion-aware-3dgs) · [LeoQLi/VA-GS](https://github.com/LeoQLi/VA-GS) · [LinjieLyu/SADGS](https://github.com/LinjieLyu/SADGS) · [InterDigitalInc/CAFe-GS](https://github.com/InterDigitalInc/CAFe-GS) · [tianhaoxie/FACT-GS](https://github.com/tianhaoxie/FACT-GS) · [rvp-group/tgam-gs](https://github.com/rvp-group/tgam-gs) · [DepthAnything/Video-Depth-Anything](https://github.com/DepthAnything/Video-Depth-Anything) · [autonomousvision/gaussian-opacity-fields](https://github.com/autonomousvision/gaussian-opacity-fields)

## P0 · Anatomie et recalage

Recaler os puis muscles de l’avant-bras sur le MetaHuman conformé. Vérifier attaches, surfaces ouvertes, intersections et torsion. Conserver les identifiants BodyParts3D, dont FMA24440 séparément, les licences par pièce et le statut inféré. Anatomy Studio sert aussi de référence de navigation.

[Charleeh/ecorche](https://github.com/Charleeh/ecorche) · [Z-Anatomy/Models-of-human-anatomy](https://github.com/Z-Anatomy/Models-of-human-anatomy) · [anaba5is/anatomy-studio](https://github.com/anaba5is/anatomy-studio) · [slorksmo/Human-Atlas](https://github.com/slorksmo/Human-Atlas) · [HiMahendraBeniwal/female-atlas](https://github.com/HiMahendraBeniwal/female-atlas) · [ThaddeusMercy/female-anatomy-blast](https://github.com/ThaddeusMercy/female-anatomy-blast) · [zer01dollars/female-body-atlas](https://github.com/zer01dollars/female-body-atlas) · [ImliStack/Body-Atlas-3D](https://github.com/ImliStack/Body-Atlas-3D) · [MarilynKeller/HIT](https://github.com/MarilynKeller/HIT) · [MarilynKeller/SKEL](https://github.com/MarilynKeller/SKEL) · [MiliLab/SKELX](https://github.com/MiliLab/SKELX) · [biomac-group/sipp2](https://github.com/biomac-group/sipp2) · [DIDSR/VICTRE](https://github.com/DIDSR/VICTRE) · [katya-stanzy/thin-plate-spline_personalised_muscoloskeletal_model](https://github.com/katya-stanzy/thin-plate-spline_personalised_muscoloskeletal_model)

## P0 · Volumes et solveurs

Comparer fTetWild au maillage Gmsh en contrôlant les frontières de matériaux. Rejouer FEM-01 avec XPBD, Newton et NeDO sans contact. Le comparateur actuel vérifie les trajectoires. Instrumenter les réactions avant de conclure sur les forces. Le port FEMFX-UE5 est archivé et annoncé non compilable.

[newton-physics/newton](https://github.com/newton-physics/newton) · [NVIDIA/warp](https://github.com/NVIDIA/warp) · [zhojyu/nedo](https://github.com/zhojyu/nedo) · [sofa-framework/sofa](https://github.com/sofa-framework/sofa) · [ipc-sim/ipc-toolkit](https://github.com/ipc-sim/ipc-toolkit) · [GPUOpen-Effects/FEMFX](https://github.com/GPUOpen-Effects/FEMFX) · [matiasgql/FEMFX-UE5](https://github.com/matiasgql/FEMFX-UE5) · [Wumpf/femexperiments](https://github.com/Wumpf/femexperiments) · [EvelynSchwab/Chaos-flesh-meat-cube](https://github.com/EvelynSchwab/Chaos-flesh-meat-cube) · [wildmeshing/fTetWild](https://github.com/wildmeshing/fTetWild) · [NVIDIAGameWorks/kaolin](https://github.com/NVIDIAGameWorks/kaolin)

## P1 · Physique réduite

Tester POD puis cubature à erreur comparable. Mesurer aussi le décodage. Comparer Fast Complementary Dynamics sur arrêt brusque et les sous-espaces neuraux sur charges inédites. Évaluer la prédiction temporelle causale séparément.

[SofaDefrost/ModelOrderReduction](https://github.com/SofaDefrost/ModelOrderReduction) · [otmanon/simkit](https://github.com/otmanon/simkit) · [otmanon/fast_cody](https://github.com/otmanon/fast_cody) · [nmwsharp/neural-physics-subspaces](https://github.com/nmwsharp/neural-physics-subspaces) · [lawsonfulton/AutoDef](https://github.com/lawsonfulton/AutoDef) · [fabiankemper/NeuralDeformationGradients](https://github.com/fabiankemper/NeuralDeformationGradients)

## P1 · Peau, UV et matériaux

Tester peau_photos puis le rééclairage sous une lumière tenue à l’écart. Séparer pigmentation, ombre et relief. Comparer nvdiffrec sur une capture calibrée, DoRA en recherche uniquement. Ajouter Real skin et HSRD-100 après vérification des droits. Préserver UV0 et éviter de doubler les plis.

[grignarder/UVFaceFusion](https://github.com/grignarder/UVFaceFusion) · [dancasas/SMPLitex](https://github.com/dancasas/SMPLitex) · [insightlab-CG-3DV/LiteTex-GS](https://github.com/insightlab-CG-3DV/LiteTex-GS) · [maeyounes/TextureSplat](https://github.com/maeyounes/TextureSplat) · [KelianB/diff-surfel-rasterization-uv-tex](https://github.com/KelianB/diff-surfel-rasterization-uv-tex) · [jpcy/xatlas](https://github.com/jpcy/xatlas) · [ai-forever/Kandinsky3D](https://github.com/ai-forever/Kandinsky3D) · [NVlabs/nvdiffrec](https://github.com/NVlabs/nvdiffrec) · [NVlabs/nvdiffrast](https://github.com/NVlabs/nvdiffrast) · [yxuhan/DoRA](https://github.com/yxuhan/DoRA) · [compphoto/Intrinsic](https://github.com/compphoto/Intrinsic)

## P1 · Restauration et détourage

Deux essais indépendants. D’abord isoler le sujet quand deux personnes se touchent. Ensuite comparer Winky Fast et Detailed aux originaux réduits et à une méthode vidéo sur une orbite. Mesurer scintillement et dérive du visage. TaoMate-RefVSR attend ses poids. Exclure les modèles propres à LocalSR de la distillation.

[zyromay/WinkyUpscaler-2](https://github.com/zyromay/WinkyUpscaler-2) · [HerRei/local-upscale](https://github.com/HerRei/local-upscale) · [kandinskylab/kandinsky-image-sr](https://github.com/kandinskylab/kandinsky-image-sr) · [cszn/KAIR](https://github.com/cszn/KAIR) · [cszn/SCUNet](https://github.com/cszn/SCUNet) · [cszn/DPIR](https://github.com/cszn/DPIR) · [cszn/BSRGAN](https://github.com/cszn/BSRGAN) · [facebookresearch/sam2](https://github.com/facebookresearch/sam2) · [IDEA-Research/GroundingDINO](https://github.com/IDEA-Research/GroundingDINO) · [ZhengPeng7/BiRefNet](https://github.com/ZhengPeng7/BiRefNet) · [PeterL1n/RobustVideoMatting](https://github.com/PeterL1n/RobustVideoMatting)

## P1 · Corps et extrémités

Ajuster GNM Body sur les silhouettes multivues et comparer à MHR. Tester NIMBLE sur la main avec repères osseux et doigts fléchis. Vérifier les dépendances SMPL-X et les droits. IDOL reste écarté selon MOTEURS.

[facebookresearch/MHR](https://github.com/facebookresearch/MHR) · [facebookresearch/sam-3d-body](https://github.com/facebookresearch/sam-3d-body) · [yangtiming/Fast-SAM-3D-Body](https://github.com/yangtiming/Fast-SAM-3D-Body) · [facebookresearch/sapiens2](https://github.com/facebookresearch/sapiens2) · [naver/anny](https://github.com/naver/anny) · [NVlabs/SOMA-X](https://github.com/NVlabs/SOMA-X) · [geopavlakos/hamer](https://github.com/geopavlakos/hamer) · [rolpotamias/WiLoR](https://github.com/rolpotamias/WiLoR) · [pengHTYX/PSHuman](https://github.com/pengHTYX/PSHuman) · [aigc3d/LHM-plusplus](https://github.com/aigc3d/LHM-plusplus) · [XiaobenLi00/ETCH-X](https://github.com/XiaobenLi00/ETCH-X) · [mks0601/PERSONA_RELEASE](https://github.com/mks0601/PERSONA_RELEASE) · [zcai0612/UP2You](https://github.com/zcai0612/UP2You) · [yiyuzhuang/IDOL](https://github.com/yiyuzhuang/IDOL) · [reyuwei/NIMBLE_model](https://github.com/reyuwei/NIMBLE_model) · [facebookresearch/sapiens](https://github.com/facebookresearch/sapiens) · [vchoutas/smplx](https://github.com/vchoutas/smplx) · [ZhengZerong/PaMIR](https://github.com/ZhengZerong/PaMIR)

## P1 · Mouvement et muscles

Tester la cinématique avant les forces. Comparer marche Van Criekinge et courses Fukuchi et Carter sur des cycles individuels. Gait2392 pour le membre inférieur, Holzbaur pour le supérieur. En animation prescrite, ne pas réappliquer les couples au squelette. Vérifier les archives exactes des mesures et les sorties disponibles.

[opensim-org/opensim-models](https://github.com/opensim-org/opensim-models) · [MyoHub/myosuite](https://github.com/MyoHub/myosuite) · [BODIES-Lab-TU-Delft/FeMMe-msk-Model](https://github.com/BODIES-Lab-TU-Delft/FeMMe-msk-Model) · [edualvarado/SOMA](https://github.com/edualvarado/SOMA) · [opencap-org/opencap-processing](https://github.com/opencap-org/opencap-processing) · [keenon/AddBiomechanics](https://github.com/keenon/AddBiomechanics)

## P1 · Avatars de tête animés

Comparer les liaisons gaussiennes au maillage existant sur clignement, sourire et retour au neutre. Mesurer dérive des lèvres, paupières et texture. Distinguer la reconstruction vidéo des méthodes à photo unique.

[aigc3d/LAM](https://github.com/aigc3d/LAM) · [weijielyu/FaceLift](https://github.com/weijielyu/FaceLift) · [xg-chu/GAGAvatar](https://github.com/xg-chu/GAGAvatar) · [KelianB/GTAvatar](https://github.com/KelianB/GTAvatar) · [RaymondJiangkw/InstantGaussianAvatar](https://github.com/RaymondJiangkw/InstantGaussianAvatar) · [felixtaubner/cap4d](https://github.com/felixtaubner/cap4d) · [KelianB/SPARK](https://github.com/KelianB/SPARK) · [rongakowang/FRESA](https://github.com/rongakowang/FRESA) · [ShaelynZ/fhavatar](https://github.com/ShaelynZ/fhavatar) · [apple-aiml-research/ml-gaussian-head-animation](https://github.com/apple-aiml-research/ml-gaussian-head-animation) · [ShenhanQian/GaussianAvatars](https://github.com/ShenhanQian/GaussianAvatars) · [initialneil/SplattingAvatar](https://github.com/initialneil/SplattingAvatar) · [zhengyuf/IMavatar](https://github.com/zhengyuf/IMavatar) · [KwaiVGI/LivePortrait](https://github.com/KwaiVGI/LivePortrait)

## P1 · Animation corporelle et 4D

Comparer skinning, attachement aux triangles et ActionMeshV2 sur un aller-retour GLB puis PLY. Contrôler UV, dérive et covariances. Garder ActionMeshV2 en recherche non commerciale. Flash4DGS dépend de caméras synchronisées.

[facebookresearch/actionmeshv2](https://github.com/facebookresearch/actionmeshv2) · [aipixel/GaussianAvatar](https://github.com/aipixel/GaussianAvatar) · [disco-4d/Disco4D](https://github.com/disco-4d/Disco4D) · [1231234zhan/webavatar](https://github.com/1231234zhan/webavatar) · [1231234zhan/webavatar-rust](https://github.com/1231234zhan/webavatar-rust) · [KLMAV-CUC/DiGS-Avatar](https://github.com/KLMAV-CUC/DiGS-Avatar) · [alibaba/Taobao3D](https://github.com/alibaba/Taobao3D) · [humansplat/humansplat](https://github.com/humansplat/humansplat) · [antonzub99/giga](https://github.com/antonzub99/giga) · [ZhaoxinShi-beep/PUG](https://github.com/ZhaoxinShi-beep/PUG) · [gserifi/HyperGaussians](https://github.com/gserifi/HyperGaussians) · [GVGScode/GVGS](https://github.com/GVGScode/GVGS) · [YuanBaoSMadLab/OpenSplat4D](https://github.com/YuanBaoSMadLab/OpenSplat4D) · [hustvl/4DGaussians](https://github.com/hustvl/4DGaussians)

## P1 · Cheveux et vêtements

Comparer SAFE-Hair et Hair-GS sur implantation et stabilité en rotation. Pour le textile, séparer ajustement du patron avec DiffAvatar et dynamique avec Chaos Cloth ou NeDO. Mesurer glissement et pénétration avant couplage réciproque. Vérifier les sources Mohd Idris et Uçar.

[SAFE-Hair/Code](https://github.com/SAFE-Hair/Code) · [yimin-pan/hair-gs](https://github.com/yimin-pan/hair-gs) · [eth-ait/GaussianHaircut](https://github.com/eth-ait/GaussianHaircut) · [Vanessik/NeuralHaircut](https://github.com/Vanessik/NeuralHaircut) · [AIRI-Institute/HairFastGAN](https://github.com/AIRI-Institute/HairFastGAN) · [facebookresearch/DiffAvatar](https://github.com/facebookresearch/DiffAvatar)

## P1 · Édition, Mix et conversion

Commencer par sélectionner les flottants et annuler une correction. Comparer ICP rigide puis déformation locale sur deux géométries du même sujet. Vérifier les coutures et les régions hors sélection avant transfert entre sujets. Étudier splat-edit.

[MrNeRF/LichtFeld-Studio](https://github.com/MrNeRF/LichtFeld-Studio) · [playcanvas/supersplat](https://github.com/playcanvas/supersplat) · [isl-org/Open3D](https://github.com/isl-org/Open3D) · [libigl/libigl](https://github.com/libigl/libigl) · [facebookresearch/pytorch3d](https://github.com/facebookresearch/pytorch3d) · [neka-nat/probreg](https://github.com/neka-nat/probreg) · [siavashk/pycpd](https://github.com/siavashk/pycpd) · [nmwsharp/potpourri3d](https://github.com/nmwsharp/potpourri3d) · [geometrycollective/geometry-central](https://github.com/geometrycollective/geometry-central) · [cnr-isti-vclab/meshlab](https://github.com/cnr-isti-vclab/meshlab) · [cnr-isti-vclab/PyMeshLab](https://github.com/cnr-isti-vclab/PyMeshLab) · [mikedh/trimesh](https://github.com/mikedh/trimesh) · [wjakob/instant-meshes](https://github.com/wjakob/instant-meshes) · [Anttwo/SuGaR](https://github.com/Anttwo/SuGaR) · [waczjoan/gaussian-mesh-splatting](https://github.com/waczjoan/gaussian-mesh-splatting)

## P1 · Unreal, rendu et export

Rejouer les déplacements précalculés sur mesh et splats avec conversion des axes et unités. Vérifier les triangles retournés et le raccord du cou avant ML Deformer ou Chaos Flesh. Comparer OIDN 3 sur rendu bruité à référence convergée. Mesurer le temps p95 en stéréo avant toute qualification VR.

[EpicGames/OpenRigLogic](https://github.com/EpicGames/OpenRigLogic) · [EpicGames/MetaHuman-DNA-Calibration](https://github.com/EpicGames/MetaHuman-DNA-Calibration) · [poly-hammer/character-dna-addon](https://github.com/poly-hammer/character-dna-addon) · [guwinston/UEGaussianSplatting](https://github.com/guwinston/UEGaussianSplatting) · [TimChen1383/NanoGaussianSplatting](https://github.com/TimChen1383/NanoGaussianSplatting) · [RenderKit/oidn](https://github.com/RenderKit/oidn/tree/oidn3) · [Italink/GaussianSplattingForUnrealEngine](https://github.com/Italink/GaussianSplattingForUnrealEngine) · [playcanvas/engine](https://github.com/playcanvas/engine) · [mrdoob/three.js](https://github.com/mrdoob/three.js)

## Orbite depuis une photo · protocole à cinq hauteurs

[Exemple communiqué](https://splat-gallery.des.bu.pub/m/01a2c2c2-b593-72cc-87a2-e0d43bf507b2). Comparer progressivement les variantes, avec la même photo initiale et des photos réelles réservées aux juges.

1. Reproduire le témoin avec [H3](https://huggingface.co/Comfy-Org/MiniMax-H3), [ORB360 step1500](https://huggingface.co/OxBee/MiniMax-H3-ORB360-CardSpin), InfiniSplat, puis deux guides à ±30° et [CrossView](https://huggingface.co/Cseti/MiniMax-H3_Ref2VA-LoRA-CrossView-Warp_v1). Le script actuel utilise une référence vidéo entière, un guide vidéo avec zones magenta et le turbo DMD à huit étapes.
2. Figer les images. Comparer l’affinage actuel à une nouvelle initialisation sur les trois hauteurs. L’option `--depuis-brut` recharge le nuage horizontal initial. Pour une nouvelle reconstruction, préparer un lot équilibré par hauteur avec identifiants de caméra uniques. Exclure les vues de contrôle dès l’initialisation pour une mesure indépendante. Distinguer les vues synthétiques dont dérivent les guides des photos réelles jamais fournies.
3. Depuis la meilleure géométrie à trois hauteurs, produire ±60° puis réentraîner sur les cinq tours. Comparer les références 0° et ±30°. Examiner aussi ±45° si la cohérence chute. Vérifier le dos, les profils et le maintien de la vue de face.
4. Isoler les changements de génération sur un même guide. Tester références éparses et images clés, puis initialisation par rendu encodé dans le VAE et bruit contrôlé. Le graphe actuel passe le guide à MiniMaxH3AddGuide et initialise le sampler avec la sortie de MiniMaxH3ReferenceToVideo. Tester [Turbo Fusion](https://huggingface.co/lightx2v/Minimax-H3-Turbo-Fusion) à quatre ou huit étapes documentées avant l’essai à trois étapes rapporté. Relever force du bruit, sigmas et version exacte du modèle.
5. Comparer 640² × 124 et 1024² × 73 comme approximations des formats 0,4 Mpx sur 5 s et 1 Mpx sur 3 s. Adapter ensemble longueur vidéo, poses et exclusion de la dernière image répétée. Enregistrer temps par étape, pics VRAM/RAM, géométrie et identité. Les huit minutes par tour supplémentaire sur RTX 3070 8 Go et 32 Go RAM sont rapportées par l’auteur et restent à reproduire.
