# Building the iPhone IPA

Apple only allows iPhone apps to be compiled on a Mac (Xcode). This project builds the IPA
for you on a free GitHub macOS machine, so nothing needs installing on this PC except a way
to upload the folder. The IPA is **unsigned**; your IPA installer signs it on the phone.

## One-time setup (about 5 minutes)

1. Make a free account at github.com if you don't have one.
2. Install **GitHub Desktop** (desktop.github.com) and sign in.
3. In GitHub Desktop: **File > Add local repository** and pick the `100 Days` folder.
   It will offer to "create a repository here": click it, keep the defaults.
4. Click **Publish repository**. Private is fine.
   (Private repos get roughly 200 free macOS build minutes a month; one build takes ~10-15 min,
   the first one longer because it downloads Godot.)

## Build an IPA

1. On github.com open your repo > **Actions** tab > **Build iPhone IPA** > **Run workflow**.
   (Every time you commit and push changes to the game it also builds automatically.)
2. When it goes green, open the run and download **100Days-ipa** at the bottom.
   It's a zip; inside is `100Days.ipa`.
3. Send the IPA to your iPhone (AirDrop, iCloud Drive, etc.) and open it with your installer.

## After changing the game

In GitHub Desktop: write a short summary bottom-left, **Commit to main**, then **Push origin**.
A new IPA build starts automatically.

## Files involved

- `hundred_days/export_presets.cfg`: the iOS export preset (bundle id `com.hundreddays.survival`,
  iOS 15+, landscape, project-only export).
- `.github/workflows/ios-ipa.yml`: the cloud build: Godot export > Xcode compile without
  signing > zip into `Payload/` > IPA.
- `hundred_days/icon.png`: app icon (re-render with `blender_src/make_icon.py`).
