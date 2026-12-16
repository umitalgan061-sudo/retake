import io
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from tools import publish_guard as guard

ROOT = Path(__file__).resolve().parents[1]


def jpeg(gps=True, orientation=1, size=(24, 16)):
    image = Image.new("RGB", size, (120, 80, 60))
    exif = Image.Exif()
    exif[0x0110] = "Test camera"
    if orientation != 1:
        exif[0x0112] = orientation
    if gps:
        exif[0x8825] = {1: "N", 2: (41.0, 0.0, 0.0), 3: "E", 4: (29.0, 0.0, 0.0)}
    out = io.BytesIO()
    image.save(out, "JPEG", exif=exif, quality=90)
    return out.getvalue()


def scan(data):
    """Bytes from start-of-scan on: the compressed pixels."""
    return data[data.index(b"\xff\xda"):]


class LocationMetadataTest(unittest.TestCase):
    def test_gps_is_detected_and_stripped_without_touching_pixels(self):
        data = jpeg()
        self.assertTrue(guard.has_location(data))
        clean = guard.strip_jpeg_location(data)
        self.assertFalse(guard.has_location(clean))
        self.assertEqual(scan(clean), scan(data))
        self.assertEqual(Image.open(io.BytesIO(clean)).size, (24, 16))

    def test_photo_without_gps_is_left_alone(self):
        data = jpeg(gps=False)
        self.assertFalse(guard.has_location(data))
        self.assertEqual(guard.strip_jpeg_location(data), data)

    def test_rotated_photo_is_not_stripped_blindly(self):
        with self.assertRaises(ValueError):
            guard.strip_jpeg_location(jpeg(orientation=6))

    def test_gps_in_an_embedded_secondary_image_is_detected(self):
        self.assertTrue(guard.has_location(jpeg(gps=False) + jpeg(gps=True)))

    def test_xmp_gps_and_png_exif_are_detected(self):
        xmp = b"http://ns.adobe.com/xap/1.0/\x00<x:xmpmeta><rdf:Description exif:GPSLatitude='41,0N'/></x:xmpmeta>"
        base = jpeg(gps=False)
        segment = b"\xff\xe1" + (len(xmp) + 2).to_bytes(2, "big") + xmp
        self.assertTrue(guard.has_location(base[:2] + segment + base[2:]))
        png = io.BytesIO()
        exif = Image.Exif()
        exif[0x8825] = {1: "N", 2: (1.0, 0.0, 0.0)}
        Image.new("RGB", (4, 4)).save(png, "PNG", exif=exif)
        self.assertTrue(guard.has_location(png.getvalue()))


class RepositoryGuardTest(unittest.TestCase):
    def make_repo(self, root: Path, extra: dict[str, bytes]):
        policy = {
            "hosting_allow": ["index.html", "faces/manifest.json", "faces/*.jpeg"],
            "image_manifests": [{"folder": "faces", "manifest": "faces/manifest.json", "field": "images"}],
            "personal_photo_folders": {"faces": {"tracked_images": 1}},
        }
        files = {
            "index.html": b"<!doctype html>",
            "firebase.json": json.dumps({"hosting": {"public": ".", "ignore": ["firebase.json", "policy.json", "**/.*", ".git/**", "tools/**"]}}).encode(),
            "policy.json": json.dumps(policy).encode(),
            "faces/manifest.json": json.dumps({"images": ["a.jpeg"]}).encode(),
            "faces/a.jpeg": jpeg(gps=False),
            **extra,
        }
        for name, data in files.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_bytes(data)
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        subprocess.run(["git", "add", "-A"], cwd=root, check=True)
        return root / "policy.json"

    def problems(self, extra):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            policy = self.make_repo(root, extra)
            return guard.check(root, policy)

    def test_clean_repository_passes(self):
        self.assertEqual(self.problems({}), [])

    def test_unlisted_new_face_photo_is_refused_twice(self):
        found = self.problems({"faces/b.jpeg": jpeg(gps=False)})
        self.assertIn(("personal-photo-count-changed", "faces"), found)
        self.assertIn(("hosting-unlisted-photo", "faces/b.jpeg"), found)

    def test_new_published_file_type_is_refused(self):
        self.assertIn(("hosting-not-allowlisted", "notes.json"), self.problems({"notes.json": b"{}"}))

    def test_weights_embeddings_and_env_are_refused_even_when_not_published(self):
        found = self.problems({"tools/model.onnx": b"x", "tools/centroid.npy": b"x", "tools/.env": b"X=1"})
        self.assertIn(("forbidden-file", "tools/model.onnx"), found)
        self.assertIn(("forbidden-file", "tools/centroid.npy"), found)
        self.assertIn(("forbidden-file", "tools/.env"), found)

    def test_secret_patterns_are_reported_by_category_only(self):
        key = ("nv" + "api-" + "Q" * 40).encode()
        found = self.problems({"tools/config.py": b"KEY='" + key + b"'"})
        self.assertIn(("secret:nvidia-api-key", "tools/config.py"), found)
        self.assertNotIn(key.decode(), json.dumps(found))

    def test_published_photo_with_location_is_refused(self):
        found = self.problems({"faces/a.jpeg": jpeg(gps=True)})
        self.assertIn(("image-location-metadata", "faces/a.jpeg"), found)


class LiveRepositoryTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("git") and (ROOT / ".git").exists(), "needs the git checkout")
    def test_repository_passes_the_publish_guard(self):
        self.assertEqual(guard.check(ROOT), [])


if __name__ == "__main__":
    unittest.main()
