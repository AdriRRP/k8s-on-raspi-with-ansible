import importlib.util
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = REPO_ROOT / "workdir" / "tools" / "release_catalog_audit.py"
YAML_AVAILABLE = importlib.util.find_spec("yaml") is not None

if YAML_AVAILABLE:
    SPEC = importlib.util.spec_from_file_location("release_catalog_audit", MODULE_PATH)
    release_catalog_audit = importlib.util.module_from_spec(SPEC)
    assert SPEC.loader is not None
    sys.modules[SPEC.name] = release_catalog_audit
    SPEC.loader.exec_module(release_catalog_audit)
else:
    release_catalog_audit = None


@unittest.skipUnless(YAML_AVAILABLE, "PyYAML is required to import release_catalog_audit.py")
class ReleaseCatalogAuditTests(unittest.TestCase):
    def test_request_only_sends_github_token_to_github_api(self):
        with (
            patch.dict(os.environ, {"GITHUB_TOKEN": "test-token"}),
            patch.object(release_catalog_audit.urllib.request, "urlopen") as urlopen,
        ):
            release_catalog_audit.request(release_catalog_audit.KUBERNETES_STABLE_URL, 1)
            self.assertIsNone(urlopen.call_args.args[0].get_header("Authorization"))

            release_catalog_audit.request(f"{release_catalog_audit.GITHUB_API}/repos/owner/repo", 1)
            self.assertEqual(
                urlopen.call_args.args[0].get_header("Authorization"), "Bearer test-token"
            )

    def test_normalize_version_handles_tags_and_digest_pinned_images(self):
        self.assertEqual(release_catalog_audit.normalize_version("v1.36.3\n"), "1.36.3")
        self.assertEqual(
            release_catalog_audit.normalize_version("registry.example/app:v3.13.2@sha256:abc"),
            "3.13.2",
        )

    def test_latest_release_uses_highest_stable_semantic_version(self):
        releases = [
            {"tag_name": "chart-1.2.3", "draft": False, "prerelease": False},
            {"tag_name": "v2.0.0-rc.1", "draft": False, "prerelease": True},
            {"tag_name": "v1.2.3", "draft": False, "prerelease": False},
            {"tag_name": "v1.10.0", "draft": False, "prerelease": False},
        ]
        with patch.object(
            release_catalog_audit,
            "request",
            return_value=release_catalog_audit.json.dumps(releases).encode(),
        ):
            actual = release_catalog_audit.latest_github_release(
                "owner/repo", r"^v?\d+\.\d+\.\d+$", 1.0
            )

        self.assertEqual(actual, "v1.10.0")

    def test_latest_release_can_follow_the_current_minor_release_line(self):
        releases = [
            {"tag_name": "v2.3.5", "draft": False, "prerelease": False},
            {"tag_name": "v2.3.6", "draft": False, "prerelease": False},
            {"tag_name": "v2.4.0", "draft": False, "prerelease": False},
        ]
        with patch.object(
            release_catalog_audit,
            "request",
            return_value=release_catalog_audit.json.dumps(releases).encode(),
        ):
            actual = release_catalog_audit.latest_github_release(
                "owner/repo", r"^v?\d+\.\d+\.\d+$", 1.0, release_line=(2, 3)
            )

        self.assertEqual(actual, "v2.3.6")

    def test_latest_tag_supports_projects_with_chart_only_releases(self):
        tags = [{"name": "v0.16.0"}, {"name": "v0.16.1"}, {"name": "chart-0.17.0"}]
        with patch.object(
            release_catalog_audit,
            "request",
            return_value=release_catalog_audit.json.dumps(tags).encode(),
        ):
            actual = release_catalog_audit.latest_github_tag(
                "owner/repo", r"^v?\d+\.\d+\.\d+$", 1.0
            )

        self.assertEqual(actual, "v0.16.1")


if __name__ == "__main__":
    unittest.main()
