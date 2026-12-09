import unittest

import cv2
import numpy as np

from tools import retake_realism as rr

BOUNDS = {"x": 100.0, "y": 120.0, "width": 160.0, "height": 200.0}


def textured(seed, shape=(480, 400, 3)):
    rng = np.random.default_rng(seed)
    return np.clip(cv2.GaussianBlur(rng.uniform(0, 255, shape).astype(np.float32), (0, 0), 2.0), 0, 255).astype(np.uint8)


class FakeRenderer:
    """Stands in for the diffusion model: 'renders' a fixed photo."""

    def __init__(self, photo):
        self.photo = photo
        self.calls = []

    def render(self, crop, mask, strength, seed, identity=None, identity_scale=None):
        self.calls.append((crop.shape, float(mask.max()), strength, identity_scale))
        return cv2.resize(self.photo, (crop.shape[1], crop.shape[0]))


class RealismGeometryTest(unittest.TestCase):
    def test_crop_is_square_around_the_face_and_survives_the_image_edge(self):
        crop = rr.face_crop((480, 400), BOUNDS)
        self.assertEqual(crop.side, int(np.ceil(200 * rr.CROP_SCALE)))
        self.assertAlmostEqual(crop.x + crop.side / 2, 180, delta=1)
        image = textured(1)
        edge = rr.face_crop((480, 400), {"x": -20.0, "y": 300.0, "width": 160.0, "height": 200.0})
        patch = rr.read_crop(image, edge)
        self.assertEqual(patch.shape[:2], (edge.side, edge.side))
        written = rr.write_crop(image, edge, np.zeros_like(patch), np.ones(patch.shape[:2], np.float32))
        self.assertEqual(written.shape, image.shape)
        self.assertEqual(int(written[479, 0].max()), 0)

    def test_render_size_follows_the_crop_within_sd15_range(self):
        self.assertEqual(rr.render_size(200), 512)
        self.assertEqual(rr.render_size(640), 640)
        self.assertEqual(rr.render_size(2000), 768)
        self.assertEqual(rr.render_size(700) % 64, 0)

    def test_only_what_the_swap_changed_is_re_rendered(self):
        target = textured(2)
        swapped = target.copy()
        cv2.ellipse(swapped, (180, 230), (70, 95), 0, 0, 360, (90, 120, 170), -1)
        hair = (slice(120, 150), slice(110, 250))
        swapped[hair] = target[hair]  # the swap's mask kept the fringe
        crop = rr.face_crop(target.shape[:2], BOUNDS)
        mask = rr.face_mask(target.shape[:2], rr.changed_mask(swapped, target), BOUNDS, crop)
        self.assertGreater(float(mask[230 - crop.y, 180 - crop.x]), 0.95)
        self.assertLess(float(mask[128 - crop.y, 180 - crop.x]), 0.2)
        self.assertEqual(float(mask[5, 5]), 0.0)

    def test_render_keeps_the_swap_light_and_its_own_detail(self):
        target = textured(3)
        swapped = target.copy()
        cv2.ellipse(swapped, (180, 230), (70, 95), 0, 0, 360, (100, 130, 190), -1)
        # The 'render': fine texture on a much darker, bluer base.
        photo = np.clip(textured(9, (300, 300, 3)).astype(np.int16) - (90, 60, 40), 0, 255).astype(np.uint8)
        renderer = FakeRenderer(photo)
        out = rr.refine_face(renderer, swapped, target, BOUNDS, 0.55, identity=np.ones(512), identity_scale=1.3)
        self.assertEqual(renderer.calls[0][2:], (0.55, 1.3))
        centre = (slice(215, 245), slice(165, 195))
        # Broad colour is the swap's (the render's dark blue base is gone)...
        self.assertLess(np.abs(out[centre].mean(axis=(0, 1)) - swapped[centre].mean(axis=(0, 1))).max(), 6.0)
        # ...but there is fine detail now where the swap was flat.
        self.assertGreater(float(out[centre][:, :, 1].std()), float(swapped[centre][:, :, 1].std()) + 3.0)
        # Outside the face nothing moved.
        self.assertTrue(np.array_equal(out[:60], swapped[:60]))

    def test_nothing_to_do_without_a_changed_face(self):
        target = textured(4)
        renderer = FakeRenderer(textured(5, (300, 300, 3)))
        out = rr.refine_face(renderer, target.copy(), target, BOUNDS, 0.55)
        self.assertTrue(np.array_equal(out, target))
        self.assertEqual(renderer.calls, [])

    def test_plans_trade_strength_for_identity_guidance(self):
        self.assertGreaterEqual(len(rr.PLANS), 1)
        for identity_scale, strength in rr.PLANS:
            self.assertTrue(0.3 <= strength <= 0.8)
            self.assertTrue(0.5 <= identity_scale <= 2.0)



def face_points(cx=200.0, cy=220.0, half=80.0):
    """478 points with the face oval, nose and nose tip where they belong."""
    points = np.tile(np.float32([[cx, cy]]), (478, 1))
    for order, index in enumerate(rr.FACE_OVAL):
        theta = -np.pi / 2 + 2 * np.pi * order / len(rr.FACE_OVAL)
        points[index] = (cx + half * np.cos(theta), cy + half * 1.25 * np.sin(theta))
    for order, index in enumerate(rr.NOSE):
        theta = 2 * np.pi * order / len(rr.NOSE)
        points[index] = (cx + 14 * np.cos(theta), cy - 10 + 22 * np.sin(theta))
    points[1] = (cx, cy + 8)       # nose tip
    return points


class LowerFaceHybridTest(unittest.TestCase):
    def test_lower_face_comes_from_the_render_eyes_and_nose_from_the_swap(self):
        points = face_points()
        weight = rr.lower_face_weight(points, (480, 400))
        self.assertGreater(float(weight[290, 160]), 0.95)     # cheek / jaw
        self.assertLess(float(weight[180, 170]), 0.05)        # eye level
        self.assertLess(float(weight[215, 200]), 0.3)         # nose
        self.assertEqual(float(weight[20, 20]), 0.0)
        swap = np.full((480, 400, 3), 100, np.uint8)
        render = np.full((480, 400, 3), 30, np.uint8)
        hybrid = rr.lower_face_hybrid(swap, render, points)
        self.assertLess(int(hybrid[290, 160, 0]), 35)
        self.assertEqual(int(hybrid[180, 170, 0]), 100)


    def test_conservative_lower_face_blend_preserves_the_upper_face(self):
        points = face_points()
        swap = np.full((480, 400, 3), 100, np.uint8)
        render = np.full_like(swap, 20)
        for strength in (0.20, 0.35, 0.50):
            result = rr.lower_face_hybrid(swap, render, points, strength)
            self.assertAlmostEqual(int(result[290, 160, 0]), 100 - 80 * strength, delta=3)
            self.assertEqual(int(result[180, 170, 0]), 100)
            np.testing.assert_array_equal(result[:60], swap[:60])
        with self.assertRaises(ValueError):
            rr.lower_face_hybrid(swap, render, points, -0.1)
        with self.assertRaises(ValueError):
            rr.lower_face_hybrid(swap, render, points * float("nan"))


class IdentityEmbeddingTest(unittest.TestCase):
    def test_faceid_embedding_requires_a_finite_single_centroid(self):
        vector = rr.validated_identity(np.ones(512))
        self.assertEqual(vector.shape, (512,))
        self.assertAlmostEqual(float(np.linalg.norm(vector)), 1.0, places=5)
        for bad in (np.zeros(512), np.ones(511), np.ones((2, 512)), np.full(512, float("nan"))):
            with self.assertRaises(ValueError):
                rr.validated_identity(bad)


class WorkerPreflightTest(unittest.TestCase):
    def test_dimension_mismatch_fails_before_renderer_load(self):
        import tempfile
        import json
        from pathlib import Path
        from unittest.mock import patch
        from tools import retake_realism_worker as worker
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for path in worker.model_paths(root).values():
                path.touch()
            cv2.imwrite(str(root / "target.png"), np.zeros((81, 101, 3), np.uint8))
            cv2.imwrite(str(root / "swap.png"), np.zeros((82, 102, 3), np.uint8))
            (root / "identity.json").write_text(json.dumps([1.0] * 512))
            argv = ["worker", "--models-dir", str(root), "--swapped", str(root / "swap.png"),
                    "--target", str(root / "target.png"), "--bounds", json.dumps(BOUNDS),
                    "--identity-file", str(root / "identity.json"), "--out-dir", str(root / "out")]
            with patch("sys.argv", argv), patch.object(worker, "Renderer") as renderer:
                with self.assertRaisesRegex(SystemExit, "boyut uyuşmazlığı"):
                    worker.main()
                renderer.assert_not_called()


class PersonalModelTest(unittest.TestCase):
    def test_training_plan_follows_the_hardware(self):
        from tools import retake_personal_model as pm
        small = pm.plan("cuda", 8.0, 25, None)
        self.assertEqual((small["resolution"], small["steps"], small["checkpointing"], small["fp16"]), (512, 1000, True, True))
        big = pm.plan("cuda", 24.0, 25, None)
        self.assertFalse(big["checkpointing"])
        self.assertEqual(pm.plan("cuda", 24.0, 80, None)["steps"], pm.MAX_STEPS)
        self.assertEqual(pm.plan("cuda", 24.0, 6, None)["steps"], 400)
        self.assertEqual(pm.plan("cuda", 24.0, 25, 300)["steps"], 300)
        self.assertEqual(pm.plan("cpu", None, 25, None)["resolution"], 256)

    def test_the_personal_model_is_used_only_when_complete(self):
        import tempfile
        from pathlib import Path
        from tools.retake_realism_worker import personal_model
        with tempfile.TemporaryDirectory() as directory:
            models = Path(directory)
            self.assertIsNone(personal_model(models))
            folder = models / "personal-lora"
            folder.mkdir()
            (folder / rr.PERSONAL_WEIGHTS).write_bytes(b"x")
            self.assertIsNone(personal_model(models), "person.json missing")
            import hashlib, json
            info={"trigger":"rtkperson","weights_sha256":hashlib.sha256(b"x").hexdigest(),
                  "candidate":True,"independent_validation":False}
            (folder / "person.json").write_text(json.dumps(info))
            self.assertIsNone(personal_model(models), "unvalidated active folder must not activate")
            info.update(candidate=False,independent_validation=True)
            (folder / "person.json").write_text(json.dumps(info))
            self.assertEqual(personal_model(models), folder)
            (folder / rr.PERSONAL_WEIGHTS).write_bytes(b"changed")
            self.assertIsNone(personal_model(models))

    def test_personal_prompt_names_the_trained_person(self):
        prompt = rr.personal_prompt("rtkperson")
        self.assertIn("rtkperson person's face", prompt)
        self.assertNotIn("a real person's face", prompt)
        self.assertGreaterEqual(len(rr.PERSONAL_PLANS), 1)


if __name__ == "__main__":
    unittest.main()


class TextureOnlyRealismTest(unittest.TestCase):
    def test_texture_candidate_does_not_transfer_broad_darkness(self):
        swap = np.full((480,400,3), 120, np.uint8)
        dark = np.full_like(swap, 30)
        points = face_points()
        np.testing.assert_array_equal(rr.lower_face_texture_hybrid(swap, dark, points), swap)

    def test_texture_candidate_keeps_upper_face_and_limits_delta(self):
        swap = np.full((480,400,3), 120, np.uint8)
        render = swap.copy()
        render[260:310, 140:250:3] = 70
        result = rr.lower_face_texture_hybrid(swap, render, face_points())
        self.assertGreater(np.count_nonzero(result != swap), 0)
        np.testing.assert_array_equal(result[:200],swap[:200])
        self.assertLessEqual(np.max(np.abs(result.astype(np.int16)-swap.astype(np.int16))),5)

    def test_no_edit_worker_does_not_load_renderer(self):
        import tempfile, json
        from pathlib import Path
        from unittest.mock import patch
        from tools import retake_realism_worker as worker
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for path in worker.model_paths(root).values():
                path.touch()
            image = np.full((480,400,3),120,np.uint8)
            cv2.imwrite(str(root/"target.png"),image)
            cv2.imwrite(str(root/"swap.png"),image)
            (root/"identity.json").write_text(json.dumps([1.]*512))
            argv=["worker","--models-dir",str(root),"--swapped",str(root/"swap.png"),
                  "--target",str(root/"target.png"),"--bounds",json.dumps(BOUNDS),
                  "--identity-file",str(root/"identity.json"),"--out-dir",str(root/"out")]
            with patch("sys.argv",argv), patch.object(worker,"Renderer") as renderer:
                self.assertEqual(worker.main(),1)
                renderer.assert_not_called()

    def test_worker_report_cannot_reference_files_outside_job(self):
        import tempfile
        from pathlib import Path
        from tools.facefusion_local_server import validated_realism_outputs
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); out=root/"realism"; out.mkdir()
            good=out/"a.png"; good.touch()
            other=root/"b.png"; other.touch()
            invalid=out/"c.txt"; invalid.touch()
            report={"outputs":[{"path":str(good)},{"path":str(other)},{"path":str(good)},
                               {"path":str(invalid)},None,{"path":123}]}
            self.assertEqual(validated_realism_outputs(report,out),[good.resolve()])
            self.assertEqual(validated_realism_outputs({"outputs":None},out),[])


class AnatomyProtectedSkinTest(unittest.TestCase):
    def test_only_changed_interior_pixels_receive_bounded_texture(self):
        target=np.full((480,400,3),100,np.uint8)
        swapped=target.copy()
        cv2.ellipse(swapped,(200,220),(78,98),0,0,360,(120,135,150),-1)
        rendered=swapped.copy()
        rendered[140:315,125:275:3]=60
        pts=face_points()
        out=rr.skin_texture_candidate(swapped,rendered,target,pts)
        self.assertGreater(np.count_nonzero(out!=swapped),0)
        self.assertLessEqual(np.max(np.abs(out.astype(np.int16)-swapped.astype(np.int16))),4)
        np.testing.assert_array_equal(out[:100],swapped[:100])
        np.testing.assert_array_equal(out[215:225,195:205],swapped[215:225,195:205])
        np.testing.assert_array_equal(out[rr.changed_mask(swapped,target)==0],
                                      swapped[rr.changed_mask(swapped,target)==0])

    def test_flat_render_does_not_transfer_broad_colour(self):
        swapped=np.full((480,400,3),120,np.uint8)
        rendered=np.full_like(swapped,60)
        target=np.full_like(swapped,90)
        np.testing.assert_array_equal(rr.skin_texture_candidate(swapped,rendered,target,face_points()),swapped)

    def test_unchanged_target_and_invalid_geometry(self):
        swapped=np.full((480,400,3),120,np.uint8)
        rendered=textured(22)
        np.testing.assert_array_equal(rr.skin_texture_candidate(swapped,rendered,swapped,face_points()),swapped)
        with self.assertRaises(ValueError):
            rr.skin_texture_candidate(swapped,rendered,swapped,np.zeros((10,2)))
