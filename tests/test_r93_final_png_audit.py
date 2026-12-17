import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from tools import final_png_audit as audit

def png(color):
    out=io.BytesIO()
    Image.new("RGBA",(64,64),color).save(out,"PNG")
    return out.getvalue()

class FinalPngAuditTest(unittest.TestCase):
    def test_exact_pixel_metrics_and_overlapping_protection(self):
        original=Image.new("RGBA",(300,300),(10,20,30,255))
        result=original.copy()
        result.putpixel((0,0),(10,20,30,254))
        result.putpixel((270,270),(10,20,30,200))
        result.putpixel((100,100),(200,20,30,255))
        m=audit.protection_metrics(original,result,(50,50,200,200),[(90,90,120,120),(95,95,110,110)])
        self.assertEqual(m["outside_checked"],90000-22500)
        self.assertEqual(m["outside_changed"],2)
        self.assertEqual(m["outside_max"],55)
        self.assertEqual(m["protected_checked"],900)
        self.assertEqual(m["protected_changed"],1)
        self.assertEqual(m["protected_max"],190)
        with self.assertRaises(ValueError):
            audit.protection_metrics(original,Image.new("RGBA",(20,20)),(0,0,1,1),[])

    def test_manifest_checks_native_file_and_distinct_references(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for i in range(27):
                (root/f"{i}.png").write_bytes(png((i,20,30,255)))
            m={"case":"fixture","target":"25.png","output":"26.png",
                "references":[f"{i}.png" for i in range(25)],"face":[10,10,50,50],
                "edit":[5,5,55,55],"protected":[]}
            manifest=root/"case.json"
            def load():
                manifest.write_text(json.dumps(m),encoding="utf-8")
                return audit.load_manifest(root,"case.json")
            self.assertEqual(load()[2].size,(64,64))
            m["protected"]=[[20,20,22,22]]
            with self.assertRaises(ValueError): load()
            m["protected"]=[]
            m["references"][-1]="0.png"
            with self.assertRaises(ValueError): load()
            m["references"][-1]="24.png"
            (root/"26.png").write_bytes(b"\x89PNG\r\n\x1a\n")
            with self.assertRaises((ValueError,OSError)): load()

    def test_actual_scoring_path_uses_single_face_and_not_group_largest(self):
        refs=[png((i,20,30,255)) for i in range(25)]
        final=Image.new("RGBA",(64,64))
        with tempfile.TemporaryDirectory() as d, patch.object(audit.worker,"load_models",return_value=object()) as models, patch.object(audit.worker,"embed_largest_face",return_value=[1.0,0.0]) as embed:
            root=Path(d)
            group=audit.identity_measure(root,root,refs,final,(0,0,40,40),[(41,41,64,64)])
            self.assertEqual(group["selected_cosine"],1.0)
            self.assertIsNone(group["single_face_full_cosine"])
            self.assertEqual(embed.call_count,26)
            self.assertTrue(all(c.kwargs.get("require_single") is True for c in embed.call_args_list))
            models.assert_called_once_with(root,precheck=False)
            embed.reset_mock()
            single=audit.identity_measure(root,root,refs,final,(0,0,40,40),[])
            self.assertEqual(single["single_face_full_cosine"],1.0)
            self.assertEqual(embed.call_count,27)
            self.assertEqual(list(root.iterdir()),[])
