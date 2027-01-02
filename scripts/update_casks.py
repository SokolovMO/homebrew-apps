"""Refresh pinned casks from published manifests; verify DMGs before writing."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
APPS = {
    "multiswitcher": ("MultiSwitcher", "Keyboard layout correction", "15.0", "multi"),
    "multishift": ("MultiShift", "File conversion and tools for Finder", "14.0", "multi"),
    "returnkit": ("ReturnKit", "Save purchased iPhone apps on Mac and install them on a new iPhone", "14.0", "returnkit"),
}


def render(token, manifest):
    name, description, minimum, schema = APPS[token]
    version, build = manifest["version"], manifest["build"]
    if not isinstance(version, str) or not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Invalid release version")
    if type(build) is not int or build < 1:
        raise ValueError("Invalid build number")
    if schema == "returnkit":
        if manifest.get("product") != name or manifest.get("arch") != "arm64" or manifest.get("minimumSystemVersion") != minimum:
            raise ValueError("Unexpected platform requirements")
        expected = f"{name}-{version}-arm64.dmg"
        expected_url = f"https://sokolovmo.ru/{token}/{expected}"
        if manifest.get("url") != expected_url:
            raise ValueError("Unexpected installer URL")
        digest = manifest.get("sha256")
        size = manifest.get("size")
        cask_url = f"https://sokolovmo.ru/{token}/{name}-#{{version.csv.first}}-arm64.dmg"
        caveat_intro = (
            "    This app is free, signed ad hoc, and not notarized by Apple.\n"
            "    To install without quarantine, explicitly use:\n"
            f"      HOMEBREW_MULTI_APPS_ALLOW_UNNOTARIZED=1 brew install --cask SokolovMO/apps/{token}\n"
            "    Finish active iPhone operations and quit ReturnKit before upgrading.\n"
            "    Uninstalling this cask preserves your profiles, settings and saved IPA library."
        )
    else:
        if manifest["architecture"] != "arm64" or manifest["minimum_macos"] != minimum:
            raise ValueError("Unexpected platform requirements")
        expected = f"{name}-{version}-{build}-arm64.dmg"
        if manifest["installer"] != expected:
            raise ValueError("Unexpected installer name")
        digest = manifest["installer_sha256"]
        size = manifest["installer_bytes"]
        cask_url = f"https://sokolovmo.ru/{token}/{name}-#{{version.csv.first}}-#{{version.csv.second}}-arm64.dmg"
        caveat_intro = (
            "    This app is not notarized by Apple. To install without quarantine, explicitly use:\n"
            f"      HOMEBREW_MULTI_APPS_ALLOW_UNNOTARIZED=1 brew install --cask SokolovMO/apps/{token}\n"
            "    Updates are available inside the app and require confirmation.\n"
            "    Quit the app after current work finishes before a Homebrew upgrade.\n"
            "    Uninstalling this cask preserves your settings and history."
        )
    if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise ValueError("Invalid SHA256")
    if type(size) is not int or not 0 < size <= 1024**3:
        raise ValueError("Invalid installer size")
    return f'''cask "{token}" do
  version "{version},{build}"
  sha256 "{digest}"

  url "{cask_url}"
  name "{name}"
  desc "{description}"
  homepage "https://sokolovmo.ru/{token}/"

  auto_updates true
  depends_on arch: :arm64
  depends_on macos: :{'sequoia' if minimum == '15.0' else 'sonoma'}

  app "{name}.app"

  if ENV["HOMEBREW_MULTI_APPS_ALLOW_UNNOTARIZED"] == "1"
    postflight_steps do
      run "/usr/bin/codesign", args: ["--verify", "--deep", "--strict", "{{{{appdir}}}}/{name}.app"]
      run "/usr/bin/xattr", args: ["-dr", "com.apple.quarantine", "{{{{appdir}}}}/{name}.app"]
    end
  end

  caveats <<~EOS
{caveat_intro}
  EOS
end
'''


def download(url, destination, limit):
    # Both manifests and immutable archives must stay on the release HTTPS origin.
    with urllib.request.urlopen(url, timeout=90) as response:
        if not response.url.startswith("https://sokolovmo.ru/"):
            raise ValueError("Unexpected download redirect")
        size = 0
        digest = hashlib.sha256()
        with destination.open("wb") as output:
            while chunk := response.read(1024 * 1024):
                size += len(chunk)
                if size > limit:
                    raise ValueError("Download exceeds declared size")
                digest.update(chunk)
                output.write(chunk)
    return size, digest.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if the pinned casks need updating")
    args = parser.parse_args()
    rendered = {}
    with tempfile.TemporaryDirectory(prefix="multi-casks-") as temporary:
        folder = Path(temporary)
        for token in APPS:
            base = f"https://sokolovmo.ru/{token}/"
            manifest_file = folder / f"{token}.json"
            download(base + "latest.json", manifest_file, 65536)
            manifest = json.loads(manifest_file.read_text())
            content = render(token, manifest)
            if APPS[token][3] == "returnkit":
                installer_name = f"{APPS[token][0]}-{manifest['version']}-arm64.dmg"
                expected_size, expected_sha = manifest["size"], manifest["sha256"]
            else:
                installer_name = manifest["installer"]
                expected_size, expected_sha = manifest["installer_bytes"], manifest["installer_sha256"]
            size, digest = download(base + installer_name, folder / installer_name, expected_size)
            if (size, digest) != (expected_size, expected_sha):
                raise ValueError(f"{token}: installer size/SHA256 mismatch")
            rendered[token] = content
            print(f"Verified {token} {manifest['version']} ({manifest['build']})")
    # A failed second download never leaves a partly refreshed tap.
    stale = [token for token, content in rendered.items()
             if not (ROOT / "Casks" / f"{token}.rb").exists()
             or (ROOT / "Casks" / f"{token}.rb").read_text() != content]
    if args.check:
        if stale:
            raise SystemExit("Casks need refresh: " + ", ".join(stale))
    else:
        (ROOT / "Casks").mkdir(exist_ok=True)
        for token in stale:
            (ROOT / "Casks" / f"{token}.rb").write_text(rendered[token])


if __name__ == "__main__":
    main()
