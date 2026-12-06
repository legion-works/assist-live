# Marketplace release and validation status

Date: 2026-12-06 (UTC).
Home Assistant `2026.11.3` accepted the integration in an isolated Marketplace install trial.
It refused the app-only fixture before it wrote integration files.
It accepted the integration in the mixed fixture and did not install the app.
The project is experimental. This result does not put the project in the Marketplace catalog.

## Release and validator

The [November release notes](https://www.home-assistant.io/blog/2026/11/04/release-202611/) introduce the Marketplace and list patch `2026.11.3`.
[PyPI](https://pypi.org/project/homeassistant/2026.11.3/) and [GitHub](https://github.com/home-assistant/core/releases/tag/2026.11.3) list the stable release.
The core tag `2026.11.3` points to commit `92da9f154079459b9e547126f9bd9fce726de16a`.
The official container reports `2026.11.3` and uses the image digest in the command below.
The SHA-256 of its `integration.py` is `b18f554b8b7c78b327eb2485aeac5fe7d882a59e21db8b3a179892cb7e241ddc`.
This value agrees with the file at the core tag.

## Official rule

The [repository structure](https://contributors.home-assistant.io/marketplace/reference/repository-structure/) page says the Marketplace refuses HA OS app repositories.
Use **Settings > Apps** for HA OS apps. The [validation page](https://contributors.home-assistant.io/marketplace/reference/validation/) gives the checks before and after the file write.
The source is in `homeassistant/components/marketplace/repositories/`.
`hacs/action` and hassfest do not give a Marketplace install result.

The [released integration validator](https://github.com/home-assistant/core/blob/2026.11.3/homeassistant/components/marketplace/repositories/integration.py#L306-L329) can set the content path from `content_in_root`.
If the path is `custom_components`, it looks for the first directory in that path.
If it finds no directory and the root has `repository.json`, `repository.yaml`, or `repository.yml`, `AppRepositoryError` stops the check.
If it finds a directory, it selects the directory without this app-file check.
The mixed trial shows this difference from the general rule in the documentation.
The integration, server with HA OS app, and ESPHome component stay in different repositories.

## Install results

The trial used `git archive` from integration commit `b3eea0654986515d65c8ccfc8be10f11f39034cb`.
The [test adapter](../../tests/marketplace_install_trial.py) supplied local responses for the repository tree, metadata, and archive bytes.
It used the built-in `async_register_repository` and `async_install_repository` methods.
It did not replace the validation, archive extraction, file write, or post-write checks.
Each case ran in a new container without network access and used a temporary HA configuration directory.
The default pytest command does not run the adapter or start Docker.

| Case | Exit | Result |
| --- | --- | --- |
| `integration` | 0 | `integration: accepted; archive_requests=1; installed_manifest=yes; app_files=no` |
| `app-only` | 1 | `app-only: rejected at registration: AppRepositoryError (app_repository); archive_requests=0; installed_manifest=no` |
| `mixed` | 0 | `mixed: accepted; archive_requests=1; installed_manifest=yes; app_files=no` |
| `invalid-version` | 1 | `invalid-version: rejected at install: MarketplaceError (installed_manifest_without_version); archive_requests=1; installed_manifest=no` |

The app-only fixture has `hacs.json`, `repository.yaml`, and `probe_app/config.yaml`. It has no `custom_components` directory.
The mixed fixture adds the two app files to the integration tree.
The last case changes the manifest version only in the archive. The released check refused the written manifest and removed it.
This trial does not test the web UI, GitHub access, catalog review, a tagged release of assist-live, or integration setup.

## Check-again condition and procedure

1. Use the first stable `2026.11.x` or a subsequent stable patch in that series.
   Read the official release metadata. The `--live --record-status` probe does not run an install trial.
2. Read `homeassistant/components/marketplace/repositories/integration.py` at the release tag.
   Resolve the tag to a commit. For this trial, the command was:

   ```sh
   git ls-remote https://github.com/home-assistant/core.git refs/tags/2026.11.3 'refs/tags/2026.11.3^{}'
   ```

3. Prepare the integration archive and the local fixtures. Do not publish fixture repositories.
4. For a web UI trial, use **Settings > Marketplace** on an isolated installation on loopback.
   For a trial without network access, run the test adapter from the repository root in Bash:

   ```bash
   set -o pipefail
   revision=b3eea0654986515d65c8ccfc8be10f11f39034cb
   image=ghcr.io/home-assistant/home-assistant@sha256:24e541ddae5818bf8eb27898b9ba00d0c344a655aa5097e9e9bd4b19356be847
   for trial in integration app-only mixed invalid-version; do
     git archive "$revision" | docker run --rm -i --network none --entrypoint python \
       --mount "type=bind,src=$PWD/tests/marketplace_install_trial.py,dst=/trial.py,readonly" \
       "$image" /trial.py "$trial" "$revision"
     printf 'exit=%s\n' "$?"
   done
   ```

5. Record the acceptance of the integration and the refusal of the app-only fixture.
   Record the mixed result without a specified outcome. Run the record check:

   ```sh
   uv run python tools/check_marketplace.py --minimum 2026.11 --report docs/research/q3-marketplace.md --require-accepted
   ```

   This check must give `PASS Q3 accepted` and exit 0.

## Recorded source data

The offline gate reads this record. It does not use the network.
The `sha256` values identify the HTTP response bodies from the official sources.

```json
{
  "minimum": "2026.11",
  "checked_at": "2026-12-06",
  "status": "accepted",
  "release_version": "2026.11.3",
  "sources": {
    "pypi": {
      "url": "https://pypi.org/pypi/homeassistant/json",
      "checked_at": "2026-12-06",
      "http_status": 200,
      "sha256": "86852157bd2d9d8fd1afedbf8dece5c9454625a2437bbc622cd6896ce17078b0",
      "latest_stable": "2026.12.0",
      "target_releases": ["2026.11.0", "2026.11.1", "2026.11.2", "2026.11.3"]
    },
    "github": {
      "url": "https://api.github.com/repos/home-assistant/core/releases?per_page=100",
      "checked_at": "2026-12-06",
      "http_status": 200,
      "sha256": "4cc4f5ad9e77015cb2bc0dbff33f3f32b942b7726917cc6d620603ecd2dc2570",
      "latest_stable": "2026.12.0",
      "target_releases": ["2026.11.0", "2026.11.1", "2026.11.2", "2026.11.3"]
    },
    "release_notes": {
      "url": "https://www.home-assistant.io/blog/2026/11/04/release-202611/",
      "checked_at": "2026-12-06",
      "http_status": 200,
      "sha256": "48c97e0678802c6e06394f011f9bac4e62ad0b4cc76c2a3234b24cc84ab0a63c"
    }
  },
  "validation": {
    "integration": {
      "validator": "marketplace_install",
      "release_version": "2026.11.3",
      "checked_at": "2026-12-06",
      "outcome": "accepted",
      "source_record": "#install-results: integration"
    },
    "app_fixture": {
      "validator": "marketplace_install",
      "release_version": "2026.11.3",
      "checked_at": "2026-12-06",
      "outcome": "rejected",
      "source_record": "#install-results: app-only; AppRepositoryError"
    },
    "mixed_fixture": {
      "validator": "marketplace_install",
      "release_version": "2026.11.3",
      "checked_at": "2026-12-06",
      "outcome": "accepted",
      "source_record": "#install-results: mixed; no app files installed"
    }
  },
  "rule": {
    "url": "https://contributors.home-assistant.io/marketplace/reference/repository-structure/",
    "checked_at": "2026-12-06",
    "state": "documented",
    "quote": "The Marketplace also refuses repositories with apps for Home Assistant OS."
  },
  "validator": {
    "documentation": "https://contributors.home-assistant.io/marketplace/reference/validation/",
    "checked_at": "2026-12-06",
    "commit": "92da9f154079459b9e547126f9bd9fce726de16a",
    "tag": "2026.11.3",
    "release_version": "2026.11.3",
    "commit_date": "2026-11-23T20:47:39Z",
    "source_url": "https://github.com/home-assistant/core/blob/2026.11.3/homeassistant/components/marketplace/repositories/integration.py",
    "line": 309,
    "quote": "        if self.repository_manifest.content_in_root:\n            self.content.path.remote = \"\"\n\n        if self.content.path.remote == \"custom_components\":\n            name = get_first_directory_in_directory(self.tree, \"custom_components\")\n            if name is None:\n                if (\n                    \"repository.json\" in self.treefiles\n                    or \"repository.yaml\" in self.treefiles\n                    or \"repository.yml\" in self.treefiles\n                ):\n                    raise AppRepositoryError(self.data.full_name)"
  }
}
```
