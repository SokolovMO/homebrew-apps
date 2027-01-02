cask "returnkit" do
  version "2.0.1,11"
  sha256 "780dda93497ebff94757bda9c300eb441f567ccd66206c8eb5fbfab0f9bca093"

  url "https://sokolovmo.ru/returnkit/ReturnKit-#{version.csv.first}-arm64.dmg"
  name "ReturnKit"
  desc "Save purchased iPhone apps on Mac and install them on a new iPhone"
  homepage "https://sokolovmo.ru/returnkit/"

  auto_updates true
  depends_on arch: :arm64
  depends_on macos: :sonoma

  app "ReturnKit.app"

  if ENV["HOMEBREW_MULTI_APPS_ALLOW_UNNOTARIZED"] == "1"
    postflight_steps do
      run "/usr/bin/codesign", args: ["--verify", "--deep", "--strict", "{{appdir}}/ReturnKit.app"]
      run "/usr/bin/xattr", args: ["-dr", "com.apple.quarantine", "{{appdir}}/ReturnKit.app"]
    end
  end

  caveats <<~EOS
    This app is free, signed ad hoc, and not notarized by Apple.
    To install without quarantine, explicitly use:
      HOMEBREW_MULTI_APPS_ALLOW_UNNOTARIZED=1 brew install --cask SokolovMO/apps/returnkit
    Finish active iPhone operations and quit ReturnKit before upgrading.
    Uninstalling this cask preserves your profiles, settings and saved IPA library.
  EOS
end
