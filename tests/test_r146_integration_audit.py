"""R146: integration audit, kept as a CI guard so the layers cannot drift apart
silently. A header the browser cannot read, a missing app-shell file or a
module nothing loads would turn a measurement into a quiet "ölçülmedi" or an
offline failure, so each is checked here."""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SERVER = (ROOT / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8")
WEB_FILES = [ROOT / "app.js"] + sorted((ROOT / "src").glob("*.js"))
WEB = "\n".join(path.read_text(encoding="utf-8") for path in WEB_FILES)
SW = (ROOT / "sw.js").read_text(encoding="utf-8")

# Engine headers the browser deliberately does not read (request-only, secret,
# lab-only or engine-internal). Adding a new unexposed header means adding it here.
UNEXPOSED_BY_DESIGN = {
    "x-retake-token", "x-retake-benchmark-replay", "x-retake-local-commit", "x-retake-calibration-variant",
    "x-retake-flux-", "x-retake-png-verification", "x-retake-realism-input",
    "x-retake-ultra-peak-guard", "x-retake-ultra-peak-loss", "x-retake-ultra-peak-restores",
}


def exposed_headers() -> set[str]:
    start = SERVER.index('"Access-Control-Expose-Headers"')
    block = SERVER[start:start + 40000]
    block = block[:block.index("\n        )")]
    return {name.lower() for name in re.findall(r"X-Retake-[A-Za-z0-9-]+", block)}


class IntegrationAuditTest(unittest.TestCase):
    def test_every_header_the_web_reads_is_exposed_by_the_engine(self):
        read = {name.lower() for name in re.findall(r'headers\.get\("(X-Retake-[A-Za-z0-9-]+)"\)', WEB)}
        self.assertGreater(len(read), 30)
        self.assertEqual(sorted(read - exposed_headers()), [])

    def test_engine_headers_are_exposed_or_listed_on_purpose(self):
        sent = set()
        for path in (ROOT / "tools").glob("*.py"):
            sent |= {name.lower() for name in re.findall(r'"(X-Retake-[A-Za-z0-9-]+)"', path.read_text(encoding="utf-8"))}
        self.assertEqual(sorted(sent - exposed_headers() - UNEXPOSED_BY_DESIGN), [])
        self.assertEqual(sorted(name for name in UNEXPOSED_BY_DESIGN if name not in sent), [])

    def test_every_job_status_field_the_web_reads_is_sent_by_the_engine(self):
        fields = set(re.findall(r"\bjob\.([a-z_][a-z0-9_]*)", WEB))
        self.assertTrue({"status", "step", "stage", "cancel_requested"} <= fields)
        self.assertEqual(sorted(field for field in fields if f'"{field}"' not in SERVER), [])

    def test_every_health_field_the_status_centre_reads_is_sent_by_the_engine(self):
        status = (ROOT / "src" / "engine-status.js").read_text(encoding="utf-8")
        fields = set(re.findall(r"health\.([a-z_][a-z0-9_]*)", status))
        fields |= {key for key, _label in re.findall(r'\["([a-z_]+)", "([^"]+)"\]', status)}
        self.assertTrue({"cuda", "quality_revision", "auto_update", "gpu", "disk_free_mb", "model_integrity"} <= fields)
        self.assertEqual(sorted(field for field in fields if f'"{field}"' not in SERVER), [])

    def test_app_shell_lists_every_module_and_only_existing_files(self):
        shell = re.findall(r'"\./([^"]*)"', SW[SW.index("const APP_SHELL"):SW.index("];", SW.index("const APP_SHELL"))])
        for path in shell:
            if path:
                self.assertTrue((ROOT / path).exists(), path)
        for module in (ROOT / "src").glob("*.js"):
            self.assertIn(f"src/{module.name}", shell, module.name)

    def test_every_module_is_loaded_by_the_app(self):
        entry_points = [ROOT / "app.js", ROOT / "head-studio.html", ROOT / "index.html"] + WEB_FILES
        loaders = "\n".join(path.read_text(encoding="utf-8") for path in entry_points)
        for module in (ROOT / "src").glob("*.js"):
            name = re.escape(module.name)
            pattern = rf'(from\s+"\./(?:src/)?{name}"|import\(\s*"\./(?:src/)?{name}"\s*\)|src="\./src/{name}"|new URL\("\./{name}"|Worker\([^)]*{name})'
            self.assertRegex(loaders, pattern, module.name)

    def test_web_and_engine_revisions_agree_on_main(self):
        engine = re.search(r'QUALITY_PIPELINE_REVISION = "(portrait-quality-\d{8}-r\d+)"', SERVER).group(1)
        web = re.search(r'EXPECTED_QUALITY_REVISION = "(portrait-quality-\d{8}-r\d+)"',
                        (ROOT / "src" / "diagnostics.js").read_text(encoding="utf-8")).group(1)
        self.assertEqual(engine, web)
        shell_sw = re.search(r'SHELL_CACHE = "(retake-shell-v\d+)"', SW).group(1)
        shell_web = re.search(r'WEB_SHELL_VERSION = "(retake-shell-v\d+)"',
                              (ROOT / "src" / "diagnostics.js").read_text(encoding="utf-8")).group(1)
        self.assertEqual(shell_sw, shell_web)


if __name__ == "__main__":
    unittest.main()
