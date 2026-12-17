# Astira protected release

This folder contains the per-platform installer entry points and the PyInstaller
build definition. It builds a runnable bundle without shipping the Python
source files. PyInstaller includes the Python runtime and application
dependencies, so users do not need to install Python separately.

## Build and publish

The workflow at `.github/workflows/protected-release.yml` builds Windows x64,
Linux x64, macOS Intel, and Apple Silicon packages. Push a version tag such as
`v1.0.0` to build the packages, calculate SHA-256 checksums, and publish a
GitHub Release containing the packages and installer scripts. The Windows
`.bat` downloads and verifies its companion PowerShell installer, then that
installer downloads the application package. Installer scripts default to
`techxboss/astira`; update the repository value if the release repository
is renamed or moved.

The build workflow installs Chromium and Firefox and includes their browser
files in each package. The app creates its configuration and user-data
directories on first run. `config/api_keys.json` is intentionally excluded
from the build; never add a real API key to a release package.

To keep the application source private, run the workflow from a private build
repository and publish the resulting binaries to a separate public releases
repository. Do not publish this source repository publicly if you intend to
withhold the application source. Set the build repository variable
`ASTIRA_RELEASE_REPOSITORY` to the public repository (for example,
`OWNER/REPOSITORY`) and add an `ASTIRA_RELEASE_TOKEN` secret with permission to
create releases there. Update the `REPOSITORY` value in the installer scripts
to the same public repository. Without these settings, releases are published
to this repository.

## Install

- Windows: download `Install-Astira-Windows.bat` from the latest release and
  double-click it.
- macOS: download `Install-Astira-macOS.command` and run it from Terminal with
  `bash Install-Astira-macOS.command`.
- Linux: download `Install-Astira-Linux.sh` and run it with
  `bash Install-Astira-Linux.sh`.

The Windows installer displays download and extraction progress. After checking
the package checksum, it extracts directly into the install folder to avoid an
extra full-package copy and preserve the existing user configuration.

Installers work in the current user's account and do not request administrator
access. Operating-system permissions (microphone, camera, accessibility) are
requested by the OS when the corresponding feature is used. Linux native
libraries and macOS Gatekeeper approval cannot be silently or safely bypassed.
The macOS build is unsigned unless signing/notarization is configured.

## Protection limits

This is a binary distribution, not encryption. PyInstaller omits plain `.py`
files, but Python bytecode can be extracted and reverse-engineered; a user can
also replace or patch local files. It is not possible to guarantee that a
distributed desktop app cannot be modified.
