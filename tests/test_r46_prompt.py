"""R46: both redraw prompts forbid a larger head."""
import unittest

from tools import generative_portrait as gp


class HeadSizePromptTest(unittest.TestCase):
    def test_prompts_keep_the_head_size(self):
        self.assertIn("exactly the same size as the head in Image 1", gp.LOCAL_PROMPT)
        self.assertIn("never draw a larger head", gp.LOCAL_PROMPT)
        self.assertIn("never enlarge the head", gp.PROMPT)


if __name__ == "__main__":
    unittest.main()
