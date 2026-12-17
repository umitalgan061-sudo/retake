# Final exported PNG audit (R93)

Use this optional local diagnostic on an actual Retake PNG export, not an
engine preview. It never changes the result or the normal generation settings.
Use an offline, git-external private directory. Create a JSON manifest with
anonymous case ID, original target, final exported PNG, 25 aligned references,
selected face, permitted edit rectangle, and all other face rectangles. Paths
are relative to the private directory. Rectangle coordinates are integer
[left, top, right, bottom] (right and bottom exclusive), in original PNG pixels.
Example (replace all placeholders and supply 25 distinct references):

    {
      "case": "case-001",
      "target": "original.png",
      "output": "export.png",
      "references": ["ref01.png", "...", "ref25.png"],
      "face": [200,150,400,400],
      "edit": [160,100,440,450],
      "protected": [[500,100,600,250]]
    }

Normalize EXIF orientation first. The target and output must have identical
dimensions; the output must be a single-frame PNG. Each image is limited to
16 MP and 25 MiB. The selected face must lie inside the edit rectangle and
not overlap another protected face. These rectangles are manual annotations,
not automatically verified ground truth.

    .\tools\run_retake_final_audit.ps1 -PrivateDir C:\RetakePrivate\audit -Manifest case.json

This read-only preflight decodes both images and counts differing RGBA pixels
outside the allowed rectangle and within the union of the protected faces.
It is a Pillow decoded-pixel test, not browser color management or semantic
mask equivalence. It does not run ArcFace, download models, or write a report.

When the existing engine is fully stopped (never interrupt an active job):

    .\tools\run_retake_final_audit.ps1 -PrivateDir C:\RetakePrivate\audit -Manifest case.json -Run -EngineStopped

The tool refuses a listener on the usual engine port; do not start the engine
or another inference job concurrently. It checks the existing detector and
ArcFace model CRC sidecars, skips download prechecks and loads the installed
FaceFusion worker directly. No new model installation or HTTP photo upload.
It measures the selected crop against the 25 reference embeddings (each must
contain exactly one detected face). The full-image score is only measured
for a single detected face when no protected face is declared. Otherwise
it is unmeasured rather than selecting another person. This cosine is an
identity similarity measurement, not a biometric guarantee or photorealism
percentage. The tool does not automatically accept or reject a generated
photo. A nonzero exit indicates unavailable identity or protection failure.

A private JSON report binds the exact output bytes and reference byte bank by
SHA-256; those fingerprints, images, paths, and vectors are not printed.
Temporary images are in the private directory and removed at normal exit.
Reports are not to be committed. Synthetic tests exercise real pixel
comparison, manifest validation and mocked inference plumbing only.
Physical Windows/RTX ArcFace validation and browser-to-audit integration remain open.
