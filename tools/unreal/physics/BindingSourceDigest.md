# Win64 binding source SHA-256

The physics sidecar contract remains SHA-256 of the original PLY. The V7
prepared render-only cache uses BLAKE3 and is not interchangeable.

UE 5.8 Win64 reports show the generic FPlatformMisc::GetSHA256Signature
fallback may assert rather than return false. Avoid that API on the binding
diagnostic path. Use Windows CNG BCrypt, streaming 1 MiB blocks, with
explicit errors and cleanup. Unsupported platforms fail closed to the
existing static renderer. No additional third-party dependency is installed.

References:
- https://learn.microsoft.com/en-us/windows/win32/api/bcrypt/nf-bcrypt-bcryptcreatehash
- https://learn.microsoft.com/en-us/windows/win32/api/bcrypt/nf-bcrypt-bcrypthashdata
- https://github.com/tumourlove/monolith/issues/90 (external UE 5.8 report; not a local reproduction)

This remains a synchronous diagnostic path, not VR async binding or
deformation. Existing source size/timestamp checks remain. Hashing and
import are separate file opens; do not mutate source PLYs during import.
The native test Splatviewer.Bindings.Win64SourceSHA256 covers a known SHA
vector, wrong length and missing file. No UE/Win64 native test run here.
