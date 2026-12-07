"""Check the release publisher and reject incomplete CI results."""

import argparse
import json
import re
from pathlib import Path
from typing import Any

import yaml

REQUIRED_JOBS = {
    "lint",
    "typecheck",
    "unit",
    "ha",
    "hassfest",
    "hacs",
    "secrets",
    "ci-complete",
}
RELEASE_PIN_COMMAND = (
    "uv run --locked python tools/check_release_pin.py"
    " --manifest custom_components/assist_live/manifest.json"
    ' --pypi-version "$CLIENT_VERSION" --require-published'
)
RELEASE_DEFAULT_BRANCH = (
    "github.ref == format('refs/heads/{0}', github.event.repository.default_branch)"
)
DOWNLOAD_ARTIFACT = "actions/download-artifact@d3f86a106a0bac45b974a628896c90dbdf5c8093"
ARCHIVE_WORKFLOW = "./.github/workflows/release-artifacts.yml"
RELEASE_APPROVAL = {
    "name": "Require release authorization",
    "env": {"APPROVED": "${{ vars.ASSIST_LIVE_RELEASES_APPROVED }}"},
    "run": 'test "$APPROVED" = true',
}
RELEASE_PLEASE = {
    "id": "release",
    "uses": "googleapis/release-please-action@c2a5a2bd6a758a0937f1ddb1e8950609867ed15c",
    "with": {
        "config-file": "release-please-config.json",
        "manifest-file": ".release-please-manifest.json",
    },
}
RELEASE_INPUTS = ("release_tag", "release_sha", "release_version")
RELEASE_SOURCE = {
    "name": "Check the release tag, source commit, and version",
    "id": "release-source",
    "if": " || ".join(f"inputs.{field} != ''" for field in RELEASE_INPUTS),
    "env": {field.upper(): f"${{{{ inputs.{field} }}}}" for field in RELEASE_INPUTS},
    "run": (
        'git check-ref-format "refs/tags/$RELEASE_TAG"\n'
        'test "$(git rev-parse --verify "refs/tags/$RELEASE_TAG^{commit}")"'
        ' = "$RELEASE_SHA"\n'
        'test "$(git rev-parse HEAD)" = "$RELEASE_SHA"\n'
        "python3 -c 'import json, os; from pathlib import Path; version = "
        'json.loads(Path("custom_components/assist_live/manifest.json").read_text())'
        '["version"]; raise SystemExit(version in ("", "0.0.0") or version != '
        'os.environ["RELEASE_VERSION"])\'\n'
    ),
}
RELEASE_ARTIFACT_NAME = (
    "${{ steps.release-source.outcome == 'success' && "
    "'assist-live-release' || 'assist-live-install' }}"
)
ATTACH_COMMANDS = [
    'test -n "$RELEASE_TAG"',
    "sha256sum --check --strict assist-live.zip.sha256",
    'gh release upload --repo "$GITHUB_REPOSITORY" -- "$RELEASE_TAG"'
    " assist-live.zip assist-live.zip.sha256",
]
HA_MATRIX = [
    {"ha": "2026.10.1", "plugin": "0.13.372", "member": "minimum"},
    {"ha": "2026.10.4", "plugin": "0.13.375", "member": "current"},
    {"ha": "2026.11.3", "plugin": "0.13.375", "member": "compatibility"},
    {"ha": "2026.12.0", "plugin": "0.13.375", "member": "compatibility_december"},
]


def results_pass(needs: object) -> bool:
    if not isinstance(needs, dict) or set(needs) != REQUIRED_JOBS - {"ci-complete"}:
        return False
    if any(
        not isinstance(job, dict) or job.get("result") != "success"
        for job in needs.values()
    ):
        return False
    outputs = needs["ha"].get("outputs", {})
    return isinstance(outputs, dict) and all(
        outputs.get(member["member"]) == "success" for member in HA_MATRIX
    )


def check_release_job_commands(job: dict[str, Any]) -> None:
    if "uses" in job and job["uses"] != ARCHIVE_WORKFLOW:
        raise ValueError("release reusable workflow")
    for step in job.get("steps", []):
        if "uses" in step and not re.fullmatch(
            r"[\w.-]+/[\w./-]+@[0-9a-fA-F]{40}", step["uses"]
        ):
            raise ValueError("release action pin")
        if "${{" in step.get("run", ""):
            raise ValueError("release run interpolation")


def check_release_publisher(root: Path) -> None:
    workflows = root / ".github/workflows"
    publisher = yaml.safe_load(
        (workflows / "release-please.yml").read_text(encoding="utf-8")
    )
    archive = yaml.safe_load(
        (workflows / "release-artifacts.yml").read_text(encoding="utf-8")
    )
    release = publisher["jobs"]["release-please"]
    call = publisher["jobs"].get("archive", {})
    job = archive["jobs"]["archive"]
    build = publisher["jobs"].get("build-release", {})
    attach = publisher["jobs"].get("attach-release", {})
    if (
        publisher.get("permissions") != {"contents": "read"}
        or archive.get("permissions") != {"contents": "read"}
        or release.get("permissions") != {"contents": "write", "pull-requests": "write"}
        or build.get("permissions") != {"contents": "read"}
        or attach.get("permissions") != {"contents": "write"}
        or set(publisher["jobs"])
        != {"archive", "release-please", "build-release", "attach-release"}
        or set(archive["jobs"]) != {"archive"}
        or "permissions" in job
    ):
        raise ValueError("release publisher permissions")
    archive_steps = job["steps"]
    pins = [step for step in archive_steps if step.get("run") == RELEASE_PIN_COMMAND]
    if (
        release.get("needs") != "archive"
        or "if" in release
        or call
        != {
            "if": RELEASE_DEFAULT_BRANCH,
            "uses": ARCHIVE_WORKFLOW,
        }
        or "workflow_call" not in archive.get("on", archive.get(True, {}))
        or "if" in job
        or "continue-on-error" in job
        or len(pins) != 1
        or "if" in pins[0]
        or "continue-on-error" in pins[0]
    ):
        raise ValueError("release publisher dependency")
    trigger_keys = publisher.keys() & {"on", True}
    if len(trigger_keys) != 1 or publisher[trigger_keys.pop()] != {
        "workflow_dispatch": None
    }:
        raise ValueError("release publisher trigger")
    if (
        set(publisher) - {"name", "on", True, "permissions", "jobs"}
        or set(release) != {"needs", "runs-on", "outputs", "permissions", "steps"}
        or release.get("runs-on") != "ubuntu-latest"
        or release.get("steps") != [RELEASE_APPROVAL, RELEASE_PLEASE]
    ):
        raise ValueError("release publisher isolation")
    checkouts = [
        step
        for step in archive_steps
        if step.get("uses", "").startswith("actions/checkout@")
    ]
    expected_build = {
        "needs": "release-please",
        "if": "needs.release-please.outputs.release_created == 'true'",
        "permissions": {"contents": "read"},
        "uses": ARCHIVE_WORKFLOW,
        "with": {
            field: f"${{{{ needs.release-please.outputs.{field} }}}}"
            for field in RELEASE_INPUTS
        },
    }
    expected_checkout = {
        "ref": "${{ inputs.release_sha || github.sha }}",
        "fetch-depth": 0,
        "persist-credentials": False,
    }
    if (
        build != expected_build
        or len(checkouts) != 1
        or checkouts[0].get("with") != expected_checkout
    ):
        raise ValueError("release archive source")
    uploads = [
        step
        for step in archive_steps
        if step.get("uses", "").startswith("actions/upload-artifact@")
    ]
    if (
        archive_steps[:3] != [RELEASE_APPROVAL, checkouts[0], RELEASE_SOURCE]
        or sum(step.get("id") == "release-source" for step in archive_steps) != 1
        or len(uploads) != 1
        or uploads[0].get("with", {}).get("name") != RELEASE_ARTIFACT_NAME
    ):
        raise ValueError("release archive verification")
    steps = attach.get("steps", [])
    expected_attach_setup = [
        RELEASE_APPROVAL,
        {
            "uses": DOWNLOAD_ARTIFACT,
            "with": {
                "name": "assist-live-release",
                "path": "${{ runner.temp }}/release",
            },
        },
    ]
    expected_attach_env = {
        "GH_TOKEN": "${{ github.token }}",
        "RELEASE_TAG": "${{ needs.release-please.outputs.release_tag }}",
    }
    if (
        set(attach) != {"needs", "runs-on", "permissions", "steps"}
        or attach.get("needs") != ["release-please", "build-release"]
        or attach.get("runs-on") != "ubuntu-latest"
        or len(steps) != 3
        or steps[:2] != expected_attach_setup
        or set(steps[2]) != {"name", "working-directory", "env", "run"}
        or steps[2].get("working-directory") != "${{ runner.temp }}/release"
        or steps[2].get("env") != expected_attach_env
        or steps[2].get("run", "").splitlines() != ATTACH_COMMANDS
    ):
        raise ValueError("release attachment isolation")
    for release_job in (*publisher["jobs"].values(), job):
        check_release_job_commands(release_job)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results")
    args = parser.parse_args(argv)
    try:
        check_release_publisher(Path(__file__).resolve().parents[1])
        if args.results is not None and not results_pass(json.loads(args.results)):
            raise ValueError("incomplete CI results")
    except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError) as error:
        print(f"FAIL CI {error}")
        return 1
    print("PASS CI")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
