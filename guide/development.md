# Development

```sh
uv sync
uv run shelf            # http://localhost:8000, uses ./library and ./data
uv run pytest
uv run ruff check src tests
```

Shelf is a [FastAPI](https://fastapi.tiangolo.com) app in `src/shelf/`. The browser extensions
are in `src/shelf/extension/` and `src/shelf/extension-android/`, the Windows app in `windows/`
and the website in `docs/`.

## Releases

GitHub Actions runs ruff and the tests on every push and pull request, and publishes the
`edge` image from `master`. To make a release, set the same version in `pyproject.toml` and
`src/shelf/__init__.py`, commit, then push a tag:

```sh
git tag v0.3.0 && git push origin v0.3.0
```

The tag publishes the image as `0.3.0`, `0.3` and `latest` (and `0` from 1.0 on), and creates
a GitHub release with generated notes, the Windows installer, the wheel, the source archive and the browser
extensions (desktop and Android). A tag with a suffix, like `v0.3.0-rc1`, is marked as a pre-release.

The release also carries both extensions signed for Firefox (`shelf-capture-0.4.1.xpi`,
`shelf-capture-android-0.1.1.xpi`), named by the version in their `manifest.json`. When that
version is new, the release sends the add-on to addons.mozilla.org to be signed as an
unlisted add-on (not listed there), which usually takes a few minutes. A version signed
before is downloaded again instead, so **change an extension's version when you change
it**: addons.mozilla.org signs each version once. Signing needs an addons.mozilla.org API
key in the repository secrets `MOZ_JWT_ISSUER` and `MOZ_JWT_SECRET` (from *Tools* → *Manage
API Keys* on addons.mozilla.org); without them the release has only the unsigned zips.

The add-ons are signed first, so the release's wheel, Windows installer and container image
bundle them, and Shelf's footer offers them (`/extension.xpi`, `/extension-android.xpi`).
The image is built once the release is out. The `edge` image and other builds bundle the
signed add-ons a release has for their extension versions, and offer an extension whose
version hasn't been released yet unsigned.

Only a release shows its plain number (in the footer, `/healthz` and the browser
extension). Anything else shows the commit it was built from, like `0.2.0+g359f7ea`, with
`.dirty` if it had uncommitted changes. That includes the `edge` image, other builds, and
Shelf run from a checkout. A Docker image you build yourself needs to be told the commit,
or it shows `0.2.0+local`:

```sh
docker build --build-arg SHELF_BUILD_COMMIT=$(git rev-parse HEAD) -t shelf .
```
