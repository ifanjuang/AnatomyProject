# Sharp2 0.3.0-dev2 — validation hotfix

Overlay these files on the existing Sharp2 installation, not a new plugin. Close LichtFeld first. Preserve .venv, sources and existing results.

The reported Windows CPU test failure is caused by missing cv2. The dev2 setup already declared OpenCV, but copying a new archive does not update an existing worker environment. Install the missing dependency explicitly:

```powershell
Set-Location 'Q:\GS_Tools\Sharp2'; uv pip install --python '.\.venv\Scripts\python.exe' 'opencv-python-headless==4.11.0.86'
```

OpenCV 4.11 is selected to avoid imposing NumPy 2 on existing Python 3.12 installations. Do not install multiple OpenCV distributions into the same environment. Do not install packages into ComfyUI.

Run `powershell -NoProfile -ExecutionPolicy Bypass -File .\validate.ps1` first. The revised validator continues through independent CPU and dependency checks, records all failures and only runs the optional image smoke test when prerequisites succeed. Then run with `-SmokeImage 'Q:\Inputs\n.jpg'` if the first validation succeeds. No automatic dependency repair occurs in validation.

The setup script now explicitly imports cv2 and OpenEXR during its final verification. It is not necessary to rerun the full setup for this isolated failure.

No reconstruction or UI code is changed. Windows/CUDA tests must be run on the target machine.
