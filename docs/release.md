# Release

## Automatic releases

After CI passes on TCP1P/chainpit's current `main`, a push changing the
CLI, SDK, templates, web UI, Docker inputs or Rust dependencies triggers a
patch release. Documentation, CI and repository test changes alone skip it.
If CI failed before tagging an explicit higher version, a workflow fix
can finish that pending release without incrementing the version.
Set the Actions variable `CHAINPIT_AUTO_RELEASE=false` to pause automation.

CI updates all three version files together. An explicit higher stable
version takes precedence. The bot pushes the version commit and tag atomically,
then [dispatches Release at the tag](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/trigger-a-workflow).
Repository rules must allow that push. If dispatch alone fails, run
`gh workflow run release.yml --ref vX.Y.Z` for the existing unpublished tag.
For a failed release, rerun the failed jobs in Actions.

Manual stable tags use the same release checks. Only the GitHub release and
verified GHCR images publish by default. Set `CHAINPIT_PYPI=true` in Actions
variables to include PyPI on future tags.

## Local verification

Keep the version in crates/cli/Cargo.toml, Cargo.lock and python/pyproject.toml
identical. The CLI embeds the templates and selects the runtime tag from its
package version. From the checkout on Linux or macOS, run

```sh
python tests/version.py
cargo build --locked --release
uv build python --out-dir "$PWD/dist"
python tests/distribution.py target/release/chainpit dist
```

On Windows use target/release/chainpit.exe. Start with a fresh dist directory.
The platform jobs run `.github/scripts/platform_wheel.py BINARY PLATFORM dist`
with the wheel package installed. Select windows-x64, linux-x64 (static musl
build) or macos-arm64. Run the distribution check with `--native` to confirm
pip selects the correct wheel, installs the exact CLI bytes and generates all
ten projects in a clean environment. The universal wheel is SDK-only.

For code changes, PR checks build the wheel and CLI archives on hosted
runners and exercise a new EVM project and the [Counter import](challenges.md#import-a-foundry-counter)
from each unpacked archive. The import executes the guide's Python examples.
The shared distribution workflow has read-only repository access.
The Linux x64 archive uses the static musl target. CI also unpacks it and
creates a project offline on Debian Bookworm. Chain simulators and Python
packages retain their own platform requirements.

Download `chainpit-bundle` from a successful code PR run. It contains the
three CLI archives, four Python wheels, source distribution, TON bridge,
evm.txt and SHA256SUMS. After extraction run `sha256sum --check SHA256SUMS` on Linux
or `shasum -a 256 -c SHA256SUMS` on macOS. A missing, empty or unexpected
archive fails the build before publication.

Keep the chainpit project linked to TCP1P/chainpit through the
[PyPI trusted publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/)
for release.yml and the pypi environment. Check the
[acceptance record](acceptance.md) against the release revision.

A stable tag matching `vMAJOR.MINOR.PATCH` triggers release.yml.
It gates publication on CI, the full integration matrix and installation
tests on Windows, Linux and macOS. The release checks all ten reports for
matching input hashes and commits, then attaches the bundle, verification.json
and SHA256SUMS to GitHub. When enabled, PyPI receives the same wheels and source archive.
The workflow verifies every public digest against the [PyPI JSON API](https://docs.pypi.org/api/json/).

The [quick start](../README.md#quick-start) follows the latest release's
[`evm.txt`](https://github.com/TCP1P/chainpit/releases/latest/download/evm.txt).
Each release since 2.0.1 includes versioned wheel URLs and hashes generated
from the tested files. Use the release notes to pin a version. The
[2.0.0 installer](install/evm-2.0.0.txt) remains available.

## Container images

The Release workflow calls [Release images](../.github/workflows/images.yml)
automatically after creating the GitHub release. PyPI runs independently.
Each job matches the saved runtime to the release commit, verification.json
and tested Docker image ID. It pushes `ghcr.io/tcp1p/chainpit-<chain>:<version>`
and pulls the tag back to verify the ID. A conflicting existing ID fails the job.
Each job makes up to three attempts, checking for an existing image before
every push. Only a missing tag allows a push.

GitHub Actions uses the repository token with package write permission.
New packages start private. For anonymous pulls, a package admin must set
[package visibility](https://docs.github.com/en/packages/learn-github-packages/configuring-a-packages-access-control-and-visibility)
to public once per chain. This is irreversible.

To retry an existing release during the two-day runtime retention window,
open **Actions → Release images → Run workflow** on main and enter the
original Release run ID. Leave **Push verified images to GHCR** unchecked
to validate without publishing. No new tag or rebuild is needed.
