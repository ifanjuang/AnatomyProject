"""Verified immutable semantic artifacts, published atomically across jobs."""
import json, os, shutil, tempfile, uuid, re
from importlib.metadata import version, PackageNotFoundError
from pathlib import Path
from pipeline import Cache, file_digest

def semantic_runtime_versions():
    versions={}
    for name in ('torch','torchvision','numpy','pillow','transformers','diffusers','accelerate','huggingface-hub','safetensors','tokenizers','kernels'):
        try: versions[name]=version(name)
        except PackageNotFoundError: versions[name]=None
    return versions

def semantic_key(cache, job, mode, model, resolution, revision):
    frames=json.loads((job/'cache'/'depth_manifest.json').read_text())['frames']
    inputs=[(m['name'],file_digest(job/'cache'/(m['name']+'.png'))) for m in frames]
    return cache.key(mode,dict(model=model,resolution=resolution,revision=revision,runtime=semantic_runtime_versions()),inputs,[file_digest(Path(__file__).with_name(n)) for n in ('semantic_worker.py','source_adapters.py','gpu_budget.py','runtime_cache.py')])

def immutable_revision(revision):
    return bool(revision and re.fullmatch(r"[0-9a-fA-F]{40}",revision))

def restore(cache,key,dest):
    if not cache.valid(key): return False
    source=cache.root/key
    names=json.loads((source/'complete.json').read_text())
    for name in names:
        fd,tmp=tempfile.mkstemp(dir=dest); os.close(fd)
        try:
            shutil.copyfile(source/name,tmp)
            if file_digest(tmp)!=names[name]: return False
            os.replace(tmp,dest/name)
        finally: Path(tmp).unlink(missing_ok=True)
    return True

def publish(cache,key,files):
    if cache.valid(key): return
    with tempfile.TemporaryDirectory(dir=cache.root) as t:
        staging=Cache(t); p=staging.root/key; p.mkdir()
        for f in files: shutil.copyfile(f,p/f.name)
        staging.commit(key,[f.name for f in files])
        target=cache.root/key
        # Quarantine invalid entries; never overwrite a verified winner.
        for attempt in range(3):
            if cache.valid(key): return
            if target.exists():
                quarantine=cache.root/('.corrupt-'+uuid.uuid4().hex)
                try: target.rename(quarantine)
                except FileNotFoundError: continue
                if Cache(cache.root).valid(quarantine.name):
                    # A concurrent publisher may have won; preserve its data.
                    if not target.exists():
                        try: quarantine.rename(target)
                        except OSError: pass
                    if cache.valid(key): return
            try:
                p.rename(target); return
            except OSError:
                if cache.valid(key): return
        raise OSError('Cache publication contention')
