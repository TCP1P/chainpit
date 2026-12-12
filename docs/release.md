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

On Windows use target/release/chainpit.exe. Use a dist directory containing
one wheel. The distribution check installs it offline in a fresh virtual
environment and generates all ten projects outside the checkout.

For code changes, PR checks build the wheel and CLI archives on hosted
runners and exercise a new EVM project and the [Counter import](challenges.md#import-a-foundry-counter)
from each unpacked archive. The import executes the guide's Python examples.
The shared distribution workflow has read-only repository access.
The Linux x64 archive uses the static musl target. CI also unpacks it and
creates a project offline on Debian Bookworm. Chain simulators and Python
packages retain their own platform requirements.

Download `chainpit-bundle` from a successful code PR run. It contains the
three CLI archives, Python wheel and source distribution, TON bridge and
SHA256SUMS. After extraction run `sha256sum --check SHA256SUMS` on Linux
or `shasum -a 256 -c SHA256SUMS` on macOS. A missing, empty or unexpected
archive fails the build before publication.

Before publishing, configure the repository's GHCR package access and the
[PyPI trusted publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/)
for release.yml and the pypi environment. Check the
[acceptance record](acceptance.md) against the release revision.

An approved stable tag matching `vMAJOR.MINOR.PATCH` triggers release.yml.
It gates publication on CI, the full integration matrix and installation
tests on Windows, Linux and macOS. Each tag job saves its tested runtime.
The release checks all ten reports for matching input hashes and commits,
then loads each saved image and verifies its ID before pushing to GHCR.
Before creating the GitHub release, compare SHA-256 digests for the wheel
and source archive against the [PyPI JSON API](https://docs.pypi.org/api/json/).
The workflow runs this comparison after publishing. Release files include
verification.json and SHA256SUMS.
Set CHAINPIT_BASE when using an owner other than tcp1p.
