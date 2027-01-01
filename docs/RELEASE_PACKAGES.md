# Release packages

Every release on the project's [GitHub Releases](https://github.com/fromthelake/MK8DX-Ecosystem/releases) page
contains prebuilt packages, a `SHA256SUMS.txt` with the checksum of every file, and a `manifest.json` with the
exact source commit. File names carry a package revision (shown as `…` below); always take files from the same
release. The [changelog](../CHANGELOG.md) says what changed. With a clone of the repository you can build the
same packages yourself; see [Building the packages](#building-the-packages).

| Package | Contents | Use it for |
| --- | --- | --- |
| `mk8dx-host-local-…-amd64.zip` | Prebuilt Linux/amd64 images for website and API, MySQL and Mailpit images, Compose files, the installer (with the separate database accounts and the automatic daily backup) and launchers (`Start-MK8DX.cmd`, `tooling/start-mk8dx.sh`) | Routes A1 (one computer) and B1 (VPS) |
| `mk8dx-a2-<platform>-<arch>-….zip` | Everything for A2 on that platform: website and API images, the guided setup, pinned Python wheels, launchers and the A2 guides | Route A2: home or club network without internet (`windows-amd64`, `linux-amd64`, `linux-arm64`, `macos-arm64`, `macos-amd64` for Intel Macs) |
| `mk8dx-xampp-node-windows-….zip` | Built website and API for Node.js, a private MariaDB, Mailpit, the Apache configuration helper and the automatic daily backup | Route A3: Windows without Docker |
| `mk8dx-mijnhost-node-….zip` | Built website and API for Node.js/Passenger hosting with MariaDB and the automatic daily backup | Route B2: shared hosting |
| `mk8dx-android-debug-….apk` | CI-built debug-signed Android app for testing; remove before publishing a stable release | Test phones |
| `mk8dx-android-release-….apk` | App signed locally by the maintainer's release key | Phones; the stable release requires this file |
| `mk8dx-android-notices-….zip` | License and source notices that belong next to the APK | Distributing the APK |
| `desktop-client-….zip` | LiveTrial for Windows, with its engine, an embedded Python and every OCR model | Capture-card and video recognition |
| `tournament-tools-….zip` | Tournament Processor, Live and Connect for Windows, with an installer and launchers in all 15 languages, the live scoreboard and every OCR model (about 450 MB) | Tournament nights |
| `mk8dx-full-local-….zip` | The complete source with the hydrated asset collection and build recipes, without Git history | Building everything yourself |
| `SBOM.spdx.json` | SPDX inventory of the twelve primary CI-built packages (the debug APK and eleven ZIPs) and full-source manifest sidecar, with SHA-256 and Syft's discovered package records | Package audit; ancillary notices/guides and nested dependencies are checked separately by checksums and Verify's dependency audits |

The user guides are attached to each release as well, in all 15 languages of the game:
`MK8DX_User_Guide_EN.txt`/`.docx` (English, authoritative), `MK8DX_Handleiding_NL.txt`/`.docx` (Nederlands) and
`MK8DX_User_Guide_<locale>.txt`/`.docx` for `en-US`, `de`, `es`, `es-419`, `fr`, `fr-CA`, `it`, `ja`, `ko`, `pt`,
`ru`, `zh-CN` and `zh-TW` (machine translations of the English guide, marked as such; corrections are welcome
through the Translation correction issue form). The English and Dutch files are in [docs/install](install/), each
translation in `docs/install/translations/<locale>/` (there the TXT is `MK8DX_User_Guide.txt`, next to the
translated A2 guide `A2_HOME_GUIDE.md`), and all of them are inside the installation packages. The A2 packages also
carry the illustrated A2 guide as `docs/install/guide/<locale>.html` for every language; the setup wizard's Manual
link opens it in the browser's language. `START-HERE.html` at the A2 ZIP root is an offline language chooser for
those pages. A phone that scans the Prepare a device card can open its locale's read-only guide from the same LAN
host at `http://<installation-ip>/help/a2/<locale>.html`, before installing the certificate; this route serves only
the bundled guide's HTML, CSS, JS and PNG files and does not expose the host-only setup wizard.

The same illustrated guide is attached as one file per language to read, print or pass on:
`MK8DX_Guide_<locale>.html` (a single self-contained page: styles, script and screenshots inside, works offline) and
`MK8DX_Guide_<locale>.pdf` (A4, every computer and device, all chapters open), for `en`, `nl` and the 13 locales
above. The release workflow's `guides` job builds them from `docs/install/guide/` with
`node tooling/build_guide_bundle.mjs --output <folder>` (Playwright Chromium, CJK fonts from `fonts-noto-cjk`;
the build fails when Japanese, Korean or Chinese text has no font). Their names carry no version, so
`https://github.com/fromthelake/MK8DX-Ecosystem/releases/latest/download/MK8DX_Guide_en.pdf` always gives the
newest. They are not committed: they are generated copies of the committed, reviewed guide pages and screenshots
(about 2 MB each, 30 files), unlike the TXT/DOCX guides, which the installation packages copy from the repository.
The HTML language switcher built for a tagged release links to that same tag's guides. Write historical release
notes with tag-pinned URLs such as `https://github.com/fromthelake/MK8DX-Ecosystem/releases/download/v0.2.10/MK8DX_Guide_en.pdf`,
not `/releases/latest/download/`: an older release page must continue to open its own instructions. The evergreen
README may keep the `latest` link.
Before uploading a built host or A2 ZIP, `python -m tooling.release.verify_package_guides <zip>` checks every
packaged guide byte and manifest hash against the checked-out release commit. The release workflow runs this after
each of those ZIPs is built; a historical ZIP is checked against its own tag, never against a newer `main`.

A1, A2, A3 and B1 were installed by following their guides on 15 November 2026: A1 and A3 end to end on Windows 11, A2 end to end on
Windows 11 and on Linux in WSL 2 (macOS built but not tested), and B1 rehearsed on Ubuntu 24.04 in WSL 2 (not yet on a real VPS). B2: our own community site runs this way; the public package has not yet been installed from scratch on a new hosting account. The Android release APK is signed locally with the maintainer's retained key;
earlier public debug APKs require one uninstall before installing it. Save any results not yet sent before that
uninstall. Later updates signed with the same release key install in place.

## Check a download

```powershell
Get-FileHash '.\<file>' -Algorithm SHA256
```

Compare the whole value with the file's line in `SHA256SUMS.txt`; on Linux or macOS use `sha256sum <file>`.

GitHub's automatic **Source code (zip)** is the complete source but not an installation package. To build
from source, see the [developer guide](DEVELOPMENT.md).

## Notices that travel with every package

Each package carries `LICENSE`, `LICENSE_SCOPE.md`, `docs/THIRD_PARTY_MATERIALS.md` and
`SOURCE_FOR_BINARIES.txt`. The Android APK cannot hold loose files; the notices ZIP carries them. The MPL covers
the project's own code and documentation only; the game material inside the packages keeps its own terms (see
[Third-party materials](THIRD_PARTY_MATERIALS.md)).

## Building the packages

The product version is SemVer and every release is tagged `vX.Y.Z`. A release-candidate tag `vX.Y.Z-rc.N` is only
for testing a candidate and is removed once the stable release is published.
`productVersion` in [compatibility.json](../compatibility.json) matches the version being packaged.
The [changelog](../CHANGELOG.md) keeps future work under *Unreleased*; advance the version for the next
development release after tagging.

Pushing a tag `v*` runs `.github/workflows/release.yml`. It first checks that the tagged commit passed `Verify`,
then builds every client, source and server package (including the five A2 packages) from that exact commit. The Web and API images receive tags
derived from the release version (`ghcr.io/fromthelake/mk8dx-{web,api}:<tag>-amd64`) and are also included in
the host ZIP for offline installation. The workflow pushes those two images to GHCR (at most five attempts per image, with a
growing pause; after the fifth it fails), generates an SPDX SBOM,
attests the exact release-asset bytes, writes `SHA256SUMS.txt` and `manifest.json`, and opens a **draft** release.
The signing key stays only on the maintainer's computer; CI's debug APK is not the stable phone package.
`workflow_dispatch` builds the same package types as a dry run, with no tag, image push or release.
The Docker gateways enforce the Web CSP (the same policy the Web shell's meta tag and the Node static route
already enforce, plus `font-src` and `frame-ancestors`). They also enforce the scanner's policy under
`/scanner/`; only the scanner's worker entries (`/scanner/assets/worker/*`) may evaluate strings, which OpenCV.js
needs. See [Testing](TESTING.md) for its three parts and the browser check after a change.
Every base image is pinned by tag and digest: Node and Caddy in the Dockerfiles, MySQL and Mailpit in
`compose.yaml` and `compose.local.yaml` (Dependabot's `docker` and `docker-compose` entries move tag and digest
together; review upstream security updates in a tested PR). The release workflow fetches MySQL and Mailpit with
`host_bundle.py --pull-base-images`, by digest, and the packager refuses a local copy with another digest. A
package loads its images from a tar, where `docker load` keeps only the tag, so its Compose files name those two
images by a tag (with the content suffix below); the manifest records the digests under `baseImageDigests`.

The gateway's Caddy runs without root. The image starts as root only for its entrypoint
(`infrastructure/docker/gateway-entrypoint.sh`), which picks the user, gives `/data` and `/config` (the
`caddy_data` and `caddy_config` volumes) to it and then hands Caddy to that user with `su-exec`. The user is
`caddy` (uid/gid 10002). On a Linux host where the operator's own 0600 files are mounted (the A2 CA signer key and
setup page), Caddy runs as that operator's uid instead, so those files keep their modes. When only root could
read a mounted file (state created by root, or modes changed by hand), Caddy keeps running as root and logs
`mk8dx-gateway: ... Caddy runs as root`. The ownership change keeps every file mode (keys stay 0600) and does not
follow links. Compose files name no user, so a newer package's Compose files also start an older (root) image,
and the other way round. Docker lets processes in a container's own network namespace bind ports below 1024, so
80/443 need no extra capability. Upgrade check (2026-11-13, disposable Compose projects on Docker Desktop): the
LAN route (`tls internal`) and the A2 offline route (real `offline_lan_ca.py` material, once with Windows bind
mounts and once with uid-1000 0600 files as on Linux) were started on the previous root image, then recreated on
the new one: same root CA and the same leaf served, no file left with another owner, keys still 0600, Caddy as
uid 10002 (or 1000), and a rollback to the root image served the same chain.

Maintainers and other users can build the same packages from a clean clone with
`tooling/release/full_archive.py`, `tooling/release/host_bundle.py`, `tooling/release/non_docker_bundle.py` and
the [client recipes](CLIENT_BUILDS.md). The [hosting guide](guides/HOSTING.md#build-the-host-package-from-a-clone)
has the manual image commands. Use `host_bundle.py --version <release-tag>` to select versioned GHCR image names;
without it, local clone builds continue to use the current local image tags. Inside a package every image (API, Web,
MySQL, Mailpit) carries its tag plus the first 12 hex digits of their image ID (`…:v0.2.9-amd64-3f2a9c1d0b4e`), so two packages never load
different bytes under one tag; `PACKAGE_MANIFEST.json` lists those under `images` and the build tags under
`builtImages`. The release builds the API and Web images once per processor (job `container-images`) and the host
package and every A2 package load that build, so A1, B1 and A2 of one release share their images. Removing an
installation uses `tooling/remove_images.py`, which keeps every image another container still uses.

### Intel Mac A2 package

`cryptography` (pinned in `tooling/requirements-offline-lan.txt`) publishes no Intel Mac wheel after 48.0.1, and
48.0.1 has known security advisories. The release workflow's `macos-intel-cryptography` job therefore builds the
pinned version from source on GitHub's `macos-15-intel` runner with
`tooling/release/build_macos_intel_cryptography.sh`: OpenSSL 3.5 (checksum-pinned) is built and linked in
statically for macOS 10.15 and newer, the script refuses a wheel that links anything outside the system
libraries, and the job runs the A2 certificate and backup tests with that wheel before the `macos-amd64`
package takes it. To build it yourself on an Intel Mac with Python 3.12+, the Xcode command line tools and Rust:

```sh
sh tooling/release/build_macos_intel_cryptography.sh dist/intel-wheel
```

Pass the folder to `pip download --find-links dist/intel-wheel` when you collect the A2 wheels. When a new
`cryptography` is pinned, the same job builds that version; no other change is needed.

## Publishing a release

Before tagging, set `productVersion` in `compatibility.json` and `ecosystemVersion` in
`component-registry.json` to the new version (without the `v`) in the release pull request; the release
manifest copies `compatibility.json`.
In the same pull request, update the version and the package file names in `docs/install/MK8DX_User_Guide_EN.txt`
and `docs/install/MK8DX_Handleiding_NL.txt` and in every `docs/install/translations/<locale>/MK8DX_User_Guide.txt`
(they are attached to the release and name its files), regenerate the DOCX copies with
`python tooling/release/build_reading_guides.py` (needs python-docx; it finds every locale folder and writes
`MK8DX_User_Guide_<locale>.docx` there), rebuild the illustrated guides with `python tooling/build_guide_html.py`,
and bump the version in the release link of the Project status section of every README (`README.md` and the
14 translations in `docs/readme/`); per-version changes go in `CHANGELOG.md`, not in the READMEs.

1. Wait for the release workflow's draft and confirm all workflow jobs succeeded. Download the server ZIPs (host-local, the A2 packages, A3 and B2),
   verify their `sourceCommit` equals the tag commit, and check their internal manifests and bytes.
2. Attach the locally release-signed APK, remove the debug APK for a stable release, and keep the Android notices ZIP.
   Verify the APK signing certificate against the retained owner certificate. The earlier public APKs were debug
   builds: users must protect unsent results and uninstall once before installing the release-signed APK.
3. Refresh `manifest.json` and `SHA256SUMS.txt` **after** replacing the debug APK, so the manifest lists the
   signed APK actually attached to the final release. Run this from a checkout at the tag commit; the release
   manifest reads `compatibility.json` from that checkout. The workflow wrote both files before the signing step,
   and the user guides tell people to stop when a package has no matching checksum line:

   ```sh
   tag=vX.Y.Z   # the release being published
   commit=$(git rev-parse HEAD)
   test "$(git rev-list -n 1 "$tag")" = "$commit"
   mkdir release-check && cd release-check
   gh release download "$tag" --repo fromthelake/MK8DX-Ecosystem
   rm SHA256SUMS.txt
   python ../tooling/release/release_manifest.py . "$tag" "$commit"
   gh release upload "$tag" manifest.json --clobber --repo fromthelake/MK8DX-Ecosystem
   sha256sum -- * > SHA256SUMS.txt
   gh release upload "$tag" SHA256SUMS.txt --clobber --repo fromthelake/MK8DX-Ecosystem
   ```

4. Check that every asset has a line (`wc -l SHA256SUMS.txt` equals the number of other assets). Verify the
   unchanged downloaded CI assets with `gh attestation verify <file> -R fromthelake/MK8DX-Ecosystem` and inspect
   `SBOM.spdx.json`. The locally signed APK has separate signing-certificate evidence, not CI provenance.
   The final, locally refreshed manifest is checked by its published checksum and against the asset list; its
   original CI attestation applies only to the draft version.
   At draft review, start **every route called supported** in the release notes afresh from that draft's downloaded
   assets. Record its source commit, migrations, readiness and affected routes. For A1, load the Docker images
   inside the downloaded host ZIP even if a local image already has the same tag; a cached tag is not package
   evidence. Since v0.2.0 that means fresh A1, A2 and A3 installations. Test an upgrade with data before publishing.
   Check anonymous pulls of the matching GHCR images: newly created GitHub container packages default to private
   visibility even when linked to a public repository. The maintainer must make them public in GitHub package
   settings before describing them as public downloads.
