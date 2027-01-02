import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("update_casks", Path(__file__).resolve().parents[1] / "scripts/update_casks.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class CaskTests(unittest.TestCase):
    def manifest(self, token):
        name, _, minimum, schema = module.APPS[token]
        if schema == "returnkit":
            return dict(product=name, version="2.0.1", build=11, arch="arm64", minimumSystemVersion=minimum,
                        url=f"https://sokolovmo.ru/{token}/{name}-2.0.1-arm64.dmg", sha256="a" * 64, size=123)
        return dict(version="0.4.0", build=71, architecture="arm64", minimum_macos=minimum,
                    installer=f"{name}-0.4.0-71-arm64.dmg", installer_sha256="a" * 64, installer_bytes=123)

    def test_both_platforms_and_builds_are_pinned(self):
        for token in module.APPS:
            expected_version = 'version "2.0.1,11"' if token == "returnkit" else 'version "0.4.0,71"'
            output = module.render(token, self.manifest(token))
            self.assertIn(expected_version, output)
            self.assertIn('sha256 "' + "a" * 64 + '"', output)
            self.assertIn('depends_on arch: :arm64', output)
            self.assertIn('auto_updates true', output)
            self.assertIn('-arm64.dmg', output)
            self.assertNotIn('-arm64.zip', output)
            self.assertIn('ENV["HOMEBREW_MULTI_APPS_ALLOW_UNNOTARIZED"] == "1"', output)
            self.assertIn('/usr/bin/codesign', output)
            self.assertIn('/usr/bin/xattr', output)
            self.assertNotIn('zap ', output)

    def test_rejects_injected_and_mismatched_manifest_fields(self):
        for field, value in [("version", '1.0.0";system("bad")'), ("build", True),
                             ("installer", "../evil.dmg"), ("installer_sha256", "x" * 64),
                             ("architecture", "x86_64"), ("minimum_macos", "12.0"),
                             ("installer_bytes", -1)]:
            manifest = self.manifest("multishift")
            manifest[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                module.render("multishift", manifest)
        for field, value in [("version", "2.0.1;bad"), ("url", "https://evil.example/ReturnKit-2.0.1-arm64.dmg"),
                             ("sha256", "z" * 64), ("arch", "x86_64"), ("minimumSystemVersion", "13.0"), ("size", 0)]:
            manifest = self.manifest("returnkit")
            manifest[field] = value
            with self.subTest(token="returnkit", field=field), self.assertRaises(ValueError):
                module.render("returnkit", manifest)


if __name__ == "__main__":
    unittest.main()
