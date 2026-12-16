"""R63 (Package B): a FLUX seed that runs out of GPU memory is retried once with the same seed.

Before, one CUDA out-of-memory error on the 4th of 6 seeds threw away the whole
redraw. Now the worker releases the allocator's cache and runs the same seed
again (same seed = same picture); a second memory error, or any other error,
still ends the job as before, and the server only learns the retry count.
"""
import unittest
from types import SimpleNamespace

from tools import local_flux2_editor as editor
from tools import managed_flux2 as managed


class FakeTorch:
    def __init__(self):
        self.cuda = SimpleNamespace(synchronize=self.count, empty_cache=self.count)
        self.released = 0

    def count(self):
        self.released += 1


class OutOfMemoryError(RuntimeError):
    pass


def flaky(fail_on):
    """edit() that fails the given (seed, attempt) pairs with the given errors."""
    seen = {}

    def edit(pipe, torch, prompt, images, max_edge, seed):
        seen[seed] = seen.get(seed, 0) + 1
        error = fail_on.get((seed, seen[seed]))
        if error is not None:
            raise error
        return f"picture-{seed}"
    edit.seen = seen
    return edit


class SeedRetryTest(unittest.TestCase):
    def run_seeds(self, edit, seeds=(1, 2, 3)):
        torch, lines = FakeTorch(), []
        outputs = editor.edit_seeds(None, torch, "p", [], 512, list(seeds), log=lines.append, edit=edit)
        return outputs, torch, lines

    def test_memory_error_retries_the_same_seed_once(self):
        edit = flaky({(2, 1): OutOfMemoryError("CUDA out of memory. Tried to allocate 20 MiB")})
        outputs, torch, lines = self.run_seeds(edit)
        self.assertEqual(outputs, ["picture-1", "picture-2", "picture-3"], "same seeds, same order")
        self.assertEqual(edit.seen, {1: 1, 2: 2, 3: 1})
        self.assertEqual(lines, ["RETAKE_FLUX_OOM_RETRY=1"])
        self.assertEqual(torch.released, 2, "synchronize + empty_cache before the retry")

    def test_a_second_memory_error_still_ends_the_job(self):
        edit = flaky({(2, 1): OutOfMemoryError("x"), (2, 2): OutOfMemoryError("x")})
        with self.assertRaises(OutOfMemoryError):
            self.run_seeds(edit)

    def test_other_errors_are_not_retried(self):
        edit = flaky({(1, 1): ValueError("bad image")})
        with self.assertRaises(ValueError):
            self.run_seeds(edit)
        self.assertEqual(edit.seen, {1: 1})

    def test_memory_errors_are_recognised_by_class_or_message(self):
        self.assertTrue(editor.is_memory_error(OutOfMemoryError("anything")))
        self.assertTrue(editor.is_memory_error(RuntimeError("CUDA error: out of memory")))
        self.assertTrue(editor.is_memory_error(RuntimeError("CUDA_ERROR_OUT_OF_MEMORY")))
        self.assertFalse(editor.is_memory_error(RuntimeError("CUDA error: device-side assert")))

    def test_no_error_means_no_retry_line(self):
        outputs, torch, lines = self.run_seeds(flaky({}))
        self.assertEqual(len(outputs), 3)
        self.assertEqual((lines, torch.released), ([], 0))


class ServerSideTest(unittest.TestCase):
    def test_retry_count_is_read_from_the_worker_log_only(self):
        log = b"RETAKE_FLUX_STAGE=inference\r\nRETAKE_FLUX_OOM_RETRY=1\r\nwarning\nRETAKE_FLUX_OOM_RETRY=2\n"
        self.assertEqual(managed.oom_retries_from(log), 2)
        self.assertEqual(managed.oom_retries_from(b"RETAKE_FLUX_STAGE=output\n"), 0)
        self.assertEqual(managed.oom_retries_from(b"text RETAKE_FLUX_OOM_RETRY=9 inside a line\n"), 0)
        self.assertIn("last_oom_retries", managed.managed_diagnostics())


if __name__ == "__main__":
    unittest.main()
