param([switch]$Install)
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot/worker-env.ps1"
if (!(Get-Command uv -ErrorAction SilentlyContinue)) { throw 'Install uv first: https://docs.astral.sh/uv/' }
$packages = @($Sharp2Registry.semantic_packages)
$opts = @('--dry-run')
if ($Install) { $opts = @() }
& uv pip install --python $Sharp2Python @opts --constraint $Sharp2Constraints @packages
if ($LASTEXITCODE -ne 0) { throw 'Semantic dependency resolution failed' }
if ($Install) {
    & uv pip check --python $Sharp2Python
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    & $Sharp2Python -c "import diffusers, transformers, accelerate, safetensors, huggingface_hub; print('Semantic dependencies OK', transformers.__version__, diffusers.__version__, huggingface_hub.__version__)"
    exit $LASTEXITCODE
}
