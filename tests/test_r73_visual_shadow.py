import unittest
import numpy as np
from PIL import Image
from tools.generative_portrait import periocular_dark_lines, eyewear_shadow_header
from tools.ultra_mode import low_identity_plateau_header

class VisualShadowTest(unittest.TestCase):
    def test_dark_line_and_uniform_photo(self):
        points = [[64,48],[128,48],[96,65],[78,83],[114,83]]
        box = [22,15,170,92]
        plain = np.full((96,192,3),180,np.uint8)
        marked = plain.copy()
        marked[46:50,25:50] = 25
        before = periocular_dark_lines(Image.fromarray(plain),points,box)
        after = periocular_dark_lines(Image.fromarray(marked),points,box)
        self.assertEqual(before,(0,0,0))
        self.assertGreater(after[0],0)
        self.assertEqual(after[1:],(0,0))
        self.assertIsNone(periocular_dark_lines(Image.fromarray(plain),None,box))
        self.assertIsNone(periocular_dark_lines(Image.fromarray(plain),points,[0,0,12,12]))
        self.assertEqual(eyewear_shadow_header(None,[before,None]),"v1;mode=shadow;photo=na;1:0,0,0;2:na")

    def test_plateau_requires_measured_scores_and_aspiration(self):
        headers = {"X-Retake-Identity-Photo-Level":"0.8925", "X-Retake-Identity-Median-Similarity":"0.8"}
        result=low_identity_plateau_header([.45,.46,.461,.46,.46,.461,.462,.462],headers)
        self.assertIn("status=plateau",result)
        self.assertIn("first=8",result)
        self.assertIn("status=no-plateau",low_identity_plateau_header([.45,.46,.47,.48,.49,.50,.51,.52],headers))
        self.assertIn("status=no-plateau",low_identity_plateau_header([.45]*7,headers))
        self.assertEqual(low_identity_plateau_header([.45]*8,{}),"v1;status=unmeasured")
        self.assertEqual(low_identity_plateau_header([float("nan")],headers),"v1;status=unmeasured")
