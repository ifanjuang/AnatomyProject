# essai : bash corps_essai.sh <tete> <dossier photos corps> '<json>' <prefixe image>
cd "$(dirname "$0")"; W="${TETE_WORKER_PYTHON:-$ATELIER_RACINE/AnatomyProject-9F/generation/sharp2/.sharp2-worker/Scripts/python.exe}"; T="$ATELIER_RACINE/TESTS/Outputs/tetes/$1"; RA=$(dirname $(ls $T/travail/9F-bake*/forme.json | head -1)); PR=$("$W" -I -c "import json;print(json.load(open('$RA/forme.json'))['principale'])"|tr -d '\r'); C=$RA/$PR/cam_tete_repos.npz; A=$T/textures/albedo.png
"$W" -I -W ignore -X utf8 corps_construit.py $2 $C $A $T/corps "$3" 2>&1 | tail -12
"$W" -I -X utf8 corps_rendu.py $T/corps $C $T/corps/tete_albedo.png $4_1.jpg 0,45,90,180 corps & "$W" -I -X utf8 corps_rendu.py $T/corps $C $T/corps/tete_albedo.png $4_3.jpg 0,45,90,180 corps zoom & wait
