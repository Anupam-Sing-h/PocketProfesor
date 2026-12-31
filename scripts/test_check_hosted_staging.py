import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("check_hosted_staging.py").resolve()


class HostedStagingPreflightTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.revision = subprocess.check_output(
            ["git", "rev-parse", "--verify", "HEAD"], cwd=SCRIPT.parents[1], text=True
        ).strip()

    def setUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.approved = self.directory / "approved.json"
        self.observed = self.directory / "observed.json"
        self.target = {
            "revision": self.revision,
            "render": {
                "workspace_id": "tea-d5j11lre5dus73fidlb0",
                "service_id": "srv-syntheticstaging01",
                "origin": "https://sample-api.onrender.com",
                "plan": "free",
                "auto_deploy": False,
            },
            "vercel": {
                "team_id": "team_acmVpTqVewdSaXAFPrBlEA9x",
                "project_id": "prj_SyntheticStaging01",
                "origins": [
                    "https://sample-ui.vercel.app",
                    "https://sample-preview.vercel.app",
                ],
                "plan": "hobby",
                "protection": "all_deployments_vercel_authentication",
            },
            "supabase": {
                "project_ref": "siyqanefdrhjfzrptqrp",
                "api_origin": "https://siyqanefdrhjfzrptqrp.supabase.co",
                "meter_host": "aws-0-ap-southeast-1.pooler.supabase.com",
                "meter_port": 5432,
                "meter_database": "postgres",
                "meter_user": "api_meter.siyqanefdrhjfzrptqrp",
                "meter_sslmode": "verify-full",
            },
        }
        self.write(self.approved, self.target)
        self.write(self.observed, self.target)

    def write(self, path, document):
        path.write_text(json.dumps(document), encoding="utf-8")

    def run_cli(self, observed=None):
        return subprocess.run(
            [
                sys.executable,
                "-B",
                str(SCRIPT),
                "--approved",
                str(self.approved),
                "--observed",
                str(observed or self.observed),
            ],
            cwd=self.directory,
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )

    def assert_rejected(self, diagnostic, observed=None):
        result = self.run_cli(observed)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr, diagnostic + "\n")

    def test_independent_documents_agree_regardless_of_origin_order(self):
        self.target["vercel"]["origins"].reverse()
        self.write(self.observed, self.target)
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        self.assertEqual(
            result.stdout,
            "Offline preflight passed. The two target documents agree with each other and the local Git HEAD.\n",
        )

    def test_well_formed_changes_to_ids_and_origins_stop_the_check(self):
        for section, key, value in (
            ("render", "service_id", "srv-otherstaging"),
            ("render", "origin", "https://other-api.onrender.com"),
            ("vercel", "project_id", "prj_OtherStaging"),
            ("vercel", "origins", ["https://sample-ui.vercel.app"]),
        ):
            with self.subTest(section=section, key=key):
                target = copy.deepcopy(self.target)
                target[section][key] = value
                self.write(self.observed, target)
                self.assert_rejected(f"Target documents differ in {section}.")

    def test_excluded_ids_are_rejected_even_when_both_documents_agree(self):
        for section, key, value, diagnostic in (
            ("render", "service_id", "srv-d6km9avafjfc73ehlu7g", "Render service ID"),
            ("render", "service_id", "srv-d5j290h4tr6s73e2ka4g", "Render service ID"),
            (
                "vercel",
                "project_id",
                "prj_rmzmjy8c9bxGQ1HiXO1D2BqSeRt0",
                "Vercel project ID",
            ),
            (
                "vercel",
                "project_id",
                "prj_Yvqieoo3KRTQrX8usJhNMTY5nfNe",
                "Vercel project ID",
            ),
        ):
            with self.subTest(section=section, value=value):
                target = copy.deepcopy(self.target)
                target[section][key] = value
                self.write(self.approved, target)
                self.write(self.observed, target)
                self.assert_rejected(f"Invalid approved {diagnostic}.")

    def test_noncanonical_endpoints_are_rejected(self):
        for origin in (
            "http://sample.onrender.com",
            "https://Sample.onrender.com",
            "https://sample.onrender.com/",
            "https://sample.onrender.com:443",
            "https://sample.onrender.com/path",
            "https://sample.onrender.com?query",
            "https://sample.onrender.com#fragment",
            "https://sample.onrender.com.",
            "https://example@sample.onrender.com",
            "https://more.sample.onrender.com",
            "https://-sample.onrender.com",
        ):
            with self.subTest(origin=origin):
                self.target["render"]["origin"] = origin
                self.write(self.observed, self.target)
                self.assert_rejected("Invalid observed Render origin.")

    def test_invalid_origin_lists_are_rejected(self):
        for origins in (
            "https://sample.vercel.app",
            [],
            ["https://sample.vercel.app", "https://sample.vercel.app"],
            ["https://sample.vercel.app.invalid"],
            ["https://sample.vercel.app/"],
            [{}],
        ):
            with self.subTest(origins=origins):
                self.target["vercel"]["origins"] = origins
                self.write(self.observed, self.target)
                self.assert_rejected("Invalid observed Vercel origins.")

    def test_unknown_fields_are_rejected_without_using_input_in_diagnostics(self):
        self.target["vercel"]["synthetic-credential-marker"] = "synthetic-value-marker"
        self.write(self.observed, self.target)
        self.assert_rejected("Invalid fields in observed Vercel.")

    def test_missing_fields_are_rejected(self):
        del self.target["supabase"]["meter_sslmode"]
        self.write(self.observed, self.target)
        self.assert_rejected("Invalid fields in observed Supabase.")

    def test_settings_require_the_exact_pins_and_types(self):
        for section, key, value, diagnostic in (
            (
                "render",
                "auto_deploy",
                0,
                "Render workspace, plan or auto-deploy setting",
            ),
            (
                "render",
                "auto_deploy",
                True,
                "Render workspace, plan or auto-deploy setting",
            ),
            (
                "vercel",
                "protection",
                "preview_only",
                "Vercel team, plan or protection setting",
            ),
            ("supabase", "meter_port", 5432.0, "Supabase target settings"),
            ("supabase", "meter_host", "sample.invalid", "Supabase target settings"),
        ):
            with self.subTest(section=section, key=key, value=value):
                target = copy.deepcopy(self.target)
                target[section][key] = value
                self.write(self.observed, target)
                self.assert_rejected(f"Invalid observed {diagnostic}.")

    def test_invalid_json_and_duplicate_fields_are_rejected(self):
        for data in (
            b'{"synthetic-value-marker": invalid}',
            self.observed.read_bytes().replace(
                b'"plan": "free"', b'"plan": "paid", "plan": "free"'
            ),
            b"\xff",
        ):
            with self.subTest(data=data):
                self.observed.write_bytes(data)
                self.assert_rejected(
                    "The observed document needs valid JSON with unique fields."
                )

    def test_oversized_document_is_rejected(self):
        self.observed.write_bytes(self.observed.read_bytes() + b" " * (64 * 1024))
        self.assert_rejected("The observed document exceeds 64 KiB.")

    def test_missing_file_is_rejected(self):
        self.observed.unlink()
        self.assert_rejected(
            "The approved and observed documents must be readable regular files."
        )

    def test_same_file_is_rejected(self):
        self.assert_rejected(
            "Use different files for the approved and observed documents.",
            self.approved,
        )

    def test_hard_link_is_rejected(self):
        self.observed.unlink()
        try:
            os.link(self.approved, self.observed)
        except PermissionError:
            self.skipTest("The test filesystem denies hard-link creation.")
        self.assert_rejected(
            "Use different files for the approved and observed documents."
        )

    def test_documents_must_agree_with_the_local_revision(self):
        self.target["revision"] = "0" * 40
        self.write(self.approved, self.target)
        self.write(self.observed, self.target)
        self.assert_rejected("The reviewed revision differs from the local Git HEAD.")


if __name__ == "__main__":
    unittest.main()
