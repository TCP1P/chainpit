# Release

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
three CLI archives, four Python wheels, source distribution, TON bridge and
SHA256SUMS. After extraction run `sha256sum --check SHA256SUMS` on Linux
or `shasum -a 256 -c SHA256SUMS` on macOS. A missing, empty or unexpected
archive fails the build before publication.

Before publishing, register chainpit for TCP1P/chainpit with the
[PyPI trusted publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/)
for release.yml and the pypi environment. Check the
[acceptance record](acceptance.md) against the release revision.

An approved stable tag matching `vMAJOR.MINOR.PATCH` triggers release.yml.
It gates publication on CI, the full integration matrix and installation
tests on Windows, Linux and macOS. The release checks all ten reports for
matching input hashes and commits, then attaches the bundle, verification.json
and SHA256SUMS to GitHub. PyPI receives the same wheels and source archive.
The workflow verifies every public digest against the [PyPI JSON API](https://docs.pypi.org/api/json/).
If publisher setup is pending, finish registration and rerun the failed PyPI job.

While PyPI is pending, the [quick start](../README.md#quick-start) uses
[platform-specific GitHub wheels](install/evm-2.0.0.txt). After a new release,
create a new versioned install file from its published wheel URLs and
SHA256SUMS. Test in a clean virtual environment before changing the README.
Keep existing versioned files available for pinned installs.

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
