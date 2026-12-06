"""Run the released Marketplace against a local Git archive, without network access."""

import argparse
import asyncio
import base64
import hashlib
import inspect
import io
import json
import sys
import tarfile
import zipfile
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from aiogithubapi.models.git_tree import GitHubGitTreeEntryModel
from aiohttp import ClientSession
from homeassistant import loader
from homeassistant.components.lovelace import LOVELACE_DATA
from homeassistant.components.marketplace.base import MarketplaceManager
from homeassistant.components.marketplace.enums import RepositoryCategory
from homeassistant.components.marketplace.exceptions import MarketplaceError
from homeassistant.components.marketplace.repositories.integration import (
    IntegrationRepository,
)
from homeassistant.const import __version__ as ha_version
from homeassistant.core import HomeAssistant

HA_VERSION = "2026.11.3"
REPOSITORY = "legion-works/assist-live"
MANIFEST = "custom_components/assist_live/manifest.json"
APP_FILES = {
    "repository.yaml": b"name: Marketplace trial\n",
    "probe_app/config.yaml": (
        b"name: Probe app\nversion: 0.0.0\nslug: probe_app\n"
        b"description: Synthetic app metadata\narch:\n  - amd64\n"
    ),
}


def read_archive() -> dict[str, bytes]:
    files = {}
    with tarfile.open(fileobj=sys.stdin.buffer, mode="r|") as archive:
        for member in archive:
            if member.isfile():
                stream = archive.extractfile(member)
                assert stream is not None
                files[member.name] = stream.read()
            elif not member.isdir():
                raise ValueError(f"Unexpected archive member type: {member.name}")
    return files


class LocalSource:
    """Supply fixture data at the GitHub client and HTTP download boundaries."""

    def __init__(self, files: dict[str, bytes], revision: str, *, bad_version: bool):
        self.files = files
        self.revision = revision
        self.tree = [
            GitHubGitTreeEntryModel({"path": name, "type": "blob"}) for name in files
        ]
        directories = {
            parent.as_posix()
            for name in files
            for parent in PurePosixPath(name).parents
            if parent != PurePosixPath(".")
        }
        self.tree.extend(
            GitHubGitTreeEntryModel({"path": name, "type": "tree"})
            for name in sorted(directories)
        )
        self.archive_requests = 0
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, content in files.items():
                if bad_version and name == MANIFEST:
                    manifest = json.loads(content)
                    manifest["version"] = "not a version!"
                    content = json.dumps(manifest).encode()
                archive.writestr(f"assist-live-main/{name}", content)
        self.archive = buffer.getvalue()

    async def repository(self, name, **kwargs):
        assert name == REPOSITORY
        data = {"id": 1, "full_name": name, "default_branch": "main", "archived": False}
        model = SimpleNamespace(**data, as_dict=data, pushed_at=None)
        return SimpleNamespace(data=model, etag=self.revision)

    async def contents(self, *, repository, path, params):
        assert repository == REPOSITORY and params["ref"] == "main"
        return SimpleNamespace(
            data=SimpleNamespace(content=base64.b64encode(self.files[path]).decode())
        )

    async def get_tree(self, *, repository, tree_sha, params):
        assert repository == REPOSITORY and tree_sha == "main" and params["recursive"]
        return SimpleNamespace(data=SimpleNamespace(tree=self.tree))

    async def releases(self, *, repository):
        assert repository == REPOSITORY
        return SimpleNamespace(data=[])

    async def branch(self, *, endpoint):
        assert endpoint == f"/repos/{REPOSITORY}/branches/main"
        return SimpleNamespace(data={"commit": {"sha": self.revision}})

    async def download(self, url, **kwargs):
        if url.endswith(f"/{REPOSITORY}/archive/refs/tags/main.zip"):
            return None
        if url.endswith(f"/{REPOSITORY}/archive/refs/heads/main.zip"):
            self.archive_requests += 1
            return self.archive
        for ref in ("main", self.revision[:7]):
            prefix = f"/{REPOSITORY}/{ref}/"
            if prefix in url:
                return self.files.get(url.split(prefix, 1)[1])
        raise AssertionError(f"Unexpected download URL: {url}")


async def trial(case: str, source: LocalSource, config_dir: str) -> int:
    hass = HomeAssistant(config_dir)
    loader.async_setup(hass)
    hass.data[LOVELACE_DATA] = SimpleNamespace(resource_mode="storage")
    with patch(
        "homeassistant.components.marketplace.base.async_get_clientsession",
        return_value=ClientSession(),
    ):
        manager = MarketplaceManager(hass, SimpleNamespace(data={}, options={}))
    manager.set_active_categories()
    manager.githubapi = SimpleNamespace(
        generic=source.branch,
        repos=SimpleNamespace(
            get=source.repository,
            contents=SimpleNamespace(get=source.contents),
            git=SimpleNamespace(get_tree=source.get_tree),
            releases=SimpleNamespace(list=source.releases),
        ),
    )
    stage = "registration"
    manifest_path = Path(config_dir) / MANIFEST
    try:
        with patch.object(manager, "_async_download_url", source.download):
            errors = await manager.async_register_repository(
                REPOSITORY, RepositoryCategory.INTEGRATION
            )
            if errors:
                raise errors[0]
            repository = manager.repositories.get_by_full_name(REPOSITORY)
            assert repository is not None
            stage = "install"
            await repository.async_install_repository()
        assert repository.data.installed
        assert manifest_path.read_bytes() == source.files[MANIFEST]
    except MarketplaceError as error:
        print(
            f"{case}: rejected at {stage}: {type(error).__name__} "
            f"({error.translation_key}); archive_requests={source.archive_requests}; "
            f"installed_manifest={'yes' if manifest_path.exists() else 'no'}"
        )
        return 1
    finally:
        await hass.async_block_till_done()
        await manager.session.close()
    app_files = any(
        path.name in {"probe_app", "repository.yaml"}
        for path in Path(config_dir).rglob("*")
    )
    print(
        f"{case}: accepted; archive_requests={source.archive_requests}; "
        f"installed_manifest=yes; app_files={'yes' if app_files else 'no'}"
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "case", choices=("integration", "app-only", "mixed", "invalid-version")
    )
    parser.add_argument("revision")
    args = parser.parse_args()
    print(f"HA {ha_version}; input revision {args.revision}", flush=True)
    if ha_version != HA_VERSION:
        parser.error(f"Expected HA {HA_VERSION}, not {ha_version}")
    module = Path(inspect.getfile(IntegrationRepository))
    digest = hashlib.sha256(module.read_bytes()).hexdigest()
    print(f"Validator integration.py sha256={digest}")
    files = read_archive()
    if args.case == "app-only":
        files = {"hacs.json": files["hacs.json"]}
    if args.case in ("app-only", "mixed"):
        files.update(APP_FILES)
    source = LocalSource(
        files, args.revision, bad_version=args.case == "invalid-version"
    )
    with TemporaryDirectory() as config_dir:
        return asyncio.run(trial(args.case, source, config_dir))


if __name__ == "__main__":
    sys.exit(main())
