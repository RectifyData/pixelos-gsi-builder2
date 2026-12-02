# PixelOS GSI builder

Port an official PixelOS ARM64 device ROM from the PixelOS catalog into an experimental merged ext4 GSI using MysticGSI on GitHub Actions. The donor can be any device and any Android version the catalog lists (currently Android 15, 16 or 17).

This is a firmware port, not a PixelOS source build. A completed build does not establish that Android boots in QEMU. The image includes MysticGSI's SELinux modifications and public AVB test key; it is intended for the GBL/QEMU experiment.

## Run a build

Open **Actions → Build PixelOS GSI → Run workflow** and choose:

- **device**: the catalog codename, for example `alioth`. Default `alioth`.
- **android**: `any`, `15`, `16` or `17`. `any` selects the newest build across all Android versions the catalog lists for that device.
- **build**: `latest`, an exact donor filename, or an exact SHA256 from the catalog. Default `latest`.

The workflow runs only on manual dispatch, uses a standard Ubuntu runner, and uploads a seven-day artifact containing the compressed image, checksums, manifest, the catalog listing and the build log. It does not publish a release or modify a local VM.

If the requested combination does not exist, the run stops before any download and reports which catalog builds were usable. For example, the `alioth` catalog currently has no Android 16 build.

## Where donors come from

Each PixelOS Android branch (`fifteen`, `sixteen`, `seventeen`) publishes one updater file per device, such as `API/updater/alioth.json`, in [PixelOS-AOSP/official_devices](https://github.com/PixelOS-AOSP/official_devices). `scripts/catalog.py` reads every branch for the chosen device, normalizes the two catalog layouts, and keeps only builds that have an HTTPS URL, a valid SHA256 and a supported Android version.

The Android version comes from each build's own version string, not from the branch it is listed on. One file currently listed on the `sixteen` branch is a 17.0 build and is treated as Android 17. The SDK from the catalog is cross-checked against the donor after extraction; a mismatch stops the build.

The selected build is written to `artifacts/donor.json`. `scripts/download-donor.py` downloads it and verifies size and SHA256 before anything is extracted. The full candidate list for the device is in `artifacts/catalog-builds.json` and the raw catalog files are in `artifacts/catalog/`.

`sources.json` records the catalog location, the branch-to-Android mapping and the pinned toolchains (MysticGSI and TrebleDroid's app). Donor hashes are no longer pinned there, because they change with every catalog update.

The output merges system, product and system_ext. The donor's vendor and device boot images are not part of the resulting GSI. Keep the Cuttlefish vendor, boot and kernel setup for the QEMU experiment.

## Android versions

MysticGSI provides porting assets for SDK 35 (Android 15), 36 (Android 16) and 37 (Android 17). Per-version assets are read from `patches/<sdk>/`, and generic assets from `patches/all/<major>/`. The privileged-permissions XML is taken from `patches/<sdk>/custom/` when present and falls back to the SDK 34 copy otherwise.

The pipeline was only ever run end to end with an Android 17 donor. Android 15 and 16 builds go through the same code paths, but nothing here has verified them on a real donor, so check their output before relying on it.

## PHH Treble Settings

The workflow compiles the pinned [TrebleDroid app](https://github.com/TrebleDroid/treble_app) and retains MysticGSI's PHH scripts and device overlays for the donor's Android version. The app's shared system UID requires the donor platform signing certificate to match. The pipeline compares the app and framework-res APK certificates before integration.

If they match, the app and privileged permission allowlist are installed. If they differ, the image is still built with the compatibility scripts, but the app is retained only as `TrebleApp-platform-key-required.apk` in the artifact. Installing that sidecar cannot solve a certificate mismatch. See `phh_installed` and `phh_limitation` in `manifest.json`. Full PHH feature compatibility still requires runtime testing.

## Inspect a result

Download the artifact from the workflow run, extract its ZIP, then verify and decompress. The image name includes the Android version and device, for example `PixelOS-17-alioth-arm64-ab-mystic.img.xz`:

```sh
shasum -a 256 -c SHA256SUMS
xz -dk PixelOS-*-arm64-ab-mystic.img.xz
```

`manifest.json` records the selected donor (`donor`), whether the donor has the `202604.cil` mapping required by the current Cuttlefish vendor, whether the init patch matched, the APK certificates, tool sources and image digest. A missing policy mapping remains a boot blocker even with permissive SELinux.

## Troubleshoot a failed build

The artifact upload runs after failures. Check the failed Actions step first, then `build.log` and `manifest.json` if present. Catalog lookup failures stop before any download. Donor size or hash mismatches stop before extraction. A donor whose SDK differs from the catalog's SDK stops the build. The runner must have at least 25 GiB free after removing unused preinstalled toolchains. A donor whose init differs from Mystic's supported instruction pattern is reported with a warning; it is not claimed to be permissive. The post-patch init binary is retained in the artifact for inspection.

If the catalog or a donor is unavailable, retry later or choose another build with the `build` input. The workflow needs no custom secrets and grants only read access to repository contents.
