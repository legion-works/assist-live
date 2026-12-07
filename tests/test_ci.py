import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from test_public_tree import denylist, git, repository  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = Path(".github/workflows")


def test_ha_plugin_is_active(request):
    assert request.config.pluginmanager.hasplugin("homeassistant")


def test_completion_requires_ha_2026_12_result():
    from tools.check_ci import results_pass

    needs = {
        job: {"result": "success"}
        for job in ("lint", "typecheck", "unit", "ha", "hassfest", "hacs", "secrets")
    }
    needs["ha"]["outputs"] = {
        "minimum": "success",
        "current": "success",
        "compatibility": "success",
    }
    assert not results_pass(needs)


@pytest.mark.parametrize("mode", ["unset", "valid", "missing", "hit"])
def test_task_privacy_branch(repository, denylist, tmp_path, mode):  # noqa: F811
    tool = repository / "tools/check_public_tree.py"
    tool.parent.mkdir()
    shutil.copy(ROOT / "tools/check_public_tree.py", tool)
    commands = yaml.safe_load((ROOT / "Taskfile.yml").read_text())["tasks"]["check"][
        "cmds"
    ]
    branch = next(
        cmd
        for cmd in commands
        if isinstance(cmd, str) and "check_public_tree.py" in cmd
    )
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    uv = bin_dir / "uv"
    uv.write_text(
        f"#!{sys.executable}\nimport os,sys\n"
        "assert sys.argv[1:4] == ['run', '--locked', 'python']\n"
        "os.execv(sys.executable, [sys.executable, *sys.argv[4:]])\n"
    )
    uv.chmod(0o755)
    env = {key: value for key, value in os.environ.items() if key != "PRIVATE_DENYLIST"}
    env["PATH"] = str(bin_dir) + os.pathsep + env["PATH"]
    if mode != "unset":
        env["PRIVATE_DENYLIST"] = str(
            denylist if mode != "missing" else tmp_path / "absent"
        )
    if mode == "hit":
        (repository / "example.txt").write_text("restricted-fixture-marker")
    result = subprocess.run(
        ["bash", "-e", "-c", branch],
        cwd=repository,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert (result.returncode == 0) is (mode in ("unset", "valid")), result.stdout
    assert ("NOT CHECKED private denylist" in result.stdout) is (mode == "unset")
    if mode in ("unset", "valid"):
        assert "PASS history secrets" in result.stdout
        assert "PASS public data matches=0" in result.stdout


@pytest.mark.parametrize("result", ["skipped", "failure", "cancelled", "success"])
def test_completion_requires_each_success(result):
    from tools.check_ci import results_pass

    jobs = {"lint", "typecheck", "unit", "ha", "hassfest", "hacs", "secrets"}
    needs: dict[str, dict[str, object]] = {job: {"result": "success"} for job in jobs}
    outputs = {
        "minimum": "success",
        "current": "success",
        "compatibility": "success",
        "compatibility_december": "success",
    }
    needs["ha"]["outputs"] = outputs
    assert results_pass(needs)
    for job in jobs:
        changed = {**needs, job: {**needs[job], "result": result}}
        assert results_pass(changed) is (result == "success")
    for member in outputs:
        changed = {
            **needs,
            "ha": {"result": "success", "outputs": {**outputs, member: result}},
        }
        assert results_pass(changed) is (result == "success")
    assert not results_pass({})
    assert not results_pass({key: value for key, value in needs.items() if key != "ha"})
    assert not results_pass({**needs, "ha": {"result": "success"}})


def test_ci_reports_incomplete_results(capsys):
    from tools.check_ci import main

    needs: dict[str, dict[str, object]] = {
        job: {"result": "success"}
        for job in ("lint", "typecheck", "unit", "ha", "hassfest", "hacs", "secrets")
    }
    needs["ha"]["outputs"] = {"minimum": "success", "current": "success"}
    assert main(["--results", json.dumps(needs)]) == 1
    assert capsys.readouterr().out == "FAIL CI incomplete CI results\n"


@pytest.mark.parametrize(
    ("name", "job"),
    [
        ("release-please", "release-please"),
        ("release-please", "attach-release"),
        ("release-artifacts", "archive"),
    ],
)
def test_release_workflows_require_approval(name, job):
    workflow = yaml.safe_load((ROOT / WORKFLOWS / f"{name}.yml").read_text())
    guard = workflow["jobs"][job]["steps"][0]
    assert guard["env"] == {"APPROVED": "${{ vars.ASSIST_LIVE_RELEASES_APPROVED }}"}
    for value in ("", "false", "true"):
        result = subprocess.run(
            ["bash", "-e", "-c", guard["run"]],
            env={**os.environ, "APPROVED": value},
            capture_output=True,
            check=False,
        )
        assert (result.returncode == 0) is (value == "true")


def test_release_publisher_requires_archive_check_in_same_run():
    from tools.check_ci import check_release_publisher

    check_release_publisher(ROOT)


@pytest.fixture
def release_root(tmp_path):
    workflows = tmp_path / WORKFLOWS
    workflows.mkdir(parents=True)
    for name in ("release-please.yml", "release-artifacts.yml"):
        shutil.copyfile(ROOT / WORKFLOWS / name, workflows / name)
    return tmp_path


def test_release_check_runs_without_the_ci_workflow(release_root, monkeypatch, capsys):
    from tools import check_ci

    monkeypatch.setattr(check_ci, "__file__", str(release_root / "tools/check_ci.py"))
    assert check_ci.main([]) == 0
    assert capsys.readouterr().out == "PASS CI\n"


def test_release_publisher_rejects_top_level_contents_write(release_root):
    from tools.check_ci import check_release_publisher

    path = release_root / WORKFLOWS / "release-please.yml"
    workflow = yaml.safe_load(path.read_text())
    workflow["permissions"]["contents"] = "write"
    path.write_text(yaml.safe_dump(workflow))
    with pytest.raises(ValueError, match="^release publisher permissions$"):
        check_release_publisher(release_root)


@pytest.mark.parametrize(
    ("job", "action"),
    [
        ("release-please", "googleapis/release-please-action"),
        ("archive", "astral-sh/setup-uv"),
        ("archive", "actions/upload-artifact"),
    ],
)
def test_release_workflows_reject_unpinned_actions(release_root, job, action):
    from tools.check_ci import check_release_publisher

    filename = (
        "release-please.yml" if job == "release-please" else "release-artifacts.yml"
    )
    path = release_root / WORKFLOWS / filename
    workflow = yaml.safe_load(path.read_text())
    step = next(
        step
        for step in workflow["jobs"][job]["steps"]
        if step.get("uses", "").startswith(f"{action}@")
    )
    step["uses"] = f"{action}@v4"
    path.write_text(yaml.safe_dump(workflow))
    with pytest.raises(ValueError):
        check_release_publisher(release_root)


@pytest.mark.parametrize(
    "fault",
    [
        "repository-code",
        "pull_request_target",
        "push",
        "missing-approval",
        "action-with",
    ],
)
def test_release_publisher_rejects_changes_to_write_job_or_trigger(release_root, fault):
    from tools.check_ci import check_release_publisher

    path = release_root / WORKFLOWS / "release-please.yml"
    workflow = yaml.safe_load(path.read_text())
    steps = workflow["jobs"]["release-please"]["steps"]
    if fault == "repository-code":
        steps[1:1] = [
            {"uses": "actions/checkout@34e114876b0b11c390a56381ad16ebd13914f8d5"},
            {"run": "python tools/example.py"},
        ]
    elif fault == "missing-approval":
        del steps[0]
    elif fault == "action-with":
        steps[1]["with"]["config-file"] = "another-config.json"
    else:
        workflow[True][fault] = None
    path.write_text(yaml.safe_dump(workflow))
    with pytest.raises(ValueError):
        check_release_publisher(release_root)


@pytest.mark.parametrize(
    "fault",
    ["interpolation", "missing-tag-checks", "fixed-artifact-name", "no-approval"],
)
def test_release_archive_rejects_bypasses(release_root, fault):
    from tools.check_ci import check_release_publisher

    path = release_root / WORKFLOWS / "release-artifacts.yml"
    workflow = yaml.safe_load(path.read_text())
    steps = workflow["jobs"]["archive"]["steps"]
    source = next(step for step in steps if step.get("id") == "release-source")
    if fault == "interpolation":
        steps.append({"run": 'printf "%s" "${{ inputs.release_tag }}"'})
    elif fault == "missing-tag-checks":
        lines = source["run"].splitlines(keepends=True)
        assert len(lines) == 4
        source["run"] = lines[0] + lines[3]
    elif fault == "fixed-artifact-name":
        upload = next(
            step
            for step in steps
            if step.get("uses", "").startswith("actions/upload-artifact@")
        )
        upload["with"]["name"] = "assist-live-release"
    else:
        del steps[0]
    path.write_text(yaml.safe_dump(workflow))
    with pytest.raises(ValueError):
        check_release_publisher(release_root)


def test_release_attachment_cannot_check_out_repository_code(release_root):
    from tools.check_ci import check_release_publisher

    path = release_root / WORKFLOWS / "release-please.yml"
    workflow = yaml.safe_load(path.read_text())
    workflow["jobs"]["attach-release"]["steps"].insert(
        1, {"uses": "actions/checkout@v4"}
    )
    path.write_text(yaml.safe_dump(workflow))
    with pytest.raises(ValueError, match="^release attachment isolation$"):
        check_release_publisher(release_root)


def test_release_build_checks_out_without_persisted_credentials(release_root):
    from tools.check_ci import check_release_publisher

    path = release_root / WORKFLOWS / "release-artifacts.yml"
    workflow = yaml.safe_load(path.read_text())
    checkout = next(
        step
        for step in workflow["jobs"]["archive"]["steps"]
        if step.get("uses", "").startswith("actions/checkout@")
    )
    checkout["with"]["persist-credentials"] = True
    path.write_text(yaml.safe_dump(workflow))
    with pytest.raises(ValueError, match="^release archive source$"):
        check_release_publisher(release_root)


def test_release_archive_refuses_a_tag_that_points_to_another_commit(repository):  # noqa: F811
    workflow = yaml.safe_load((ROOT / WORKFLOWS / "release-artifacts.yml").read_text())
    source = next(
        step["run"]
        for step in workflow["jobs"]["archive"]["steps"]
        if step.get("id") == "release-source"
    )
    manifest = repository / "custom_components/assist_live/manifest.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text('{"version": "1.2.3"}')
    git(repository, "add", str(manifest))
    git(repository, "commit", "-m", "Packaged revision")
    git(repository, "tag", "-a", "v1.2.3", "-m", "Test fixture")
    actual = git(repository, "rev-parse", "HEAD")
    git(repository, "commit", "--allow-empty", "-m", "Unreleased revision")
    wrong = git(repository, "rev-parse", "HEAD")
    git(repository, "checkout", "--detach", actual)

    for sha, version, success in (
        (actual, "1.2.3", True),
        (actual, "1.2.4", False),
        (wrong, "1.2.3", False),
    ):
        result = subprocess.run(
            ["bash", "-e", "-c", source],
            cwd=repository,
            env={
                **os.environ,
                "RELEASE_TAG": "v1.2.3",
                "RELEASE_SHA": sha,
                "RELEASE_VERSION": version,
            },
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
        assert (result.returncode == 0) is success, result.stderr


def test_release_attachment_checks_checksum_before_upload(release_root, tmp_path):
    path = release_root / WORKFLOWS / "release-please.yml"
    workflow = yaml.safe_load(path.read_text())
    command = workflow["jobs"]["attach-release"]["steps"][-1]["run"]
    shim = tmp_path / "gh"
    shim.write_text("#!/bin/sh\nprintf 'gh: %s\\n' \"$@\"\n")
    shim.chmod(0o755)
    zip_path = tmp_path / "assist-live.zip"
    data = b"checked archive fixture"
    (tmp_path / "assist-live.zip.sha256").write_text(
        f"{hashlib.sha256(data).hexdigest()}  assist-live.zip\n"
    )
    for content, success in ((data, True), (data + b" changed", False)):
        zip_path.write_bytes(content)
        result = subprocess.run(
            ["bash", "-e", "-c", command],
            cwd=tmp_path,
            env={
                **os.environ,
                "PATH": str(tmp_path) + os.pathsep + os.environ["PATH"],
                "RELEASE_TAG": "v1.2.3",
                "GITHUB_REPOSITORY": "example/fixture",
            },
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
        assert (result.returncode == 0) is success, result.stderr
        calls = [
            line.removeprefix("gh: ")
            for line in result.stdout.splitlines()
            if line.startswith("gh: ")
        ]
        assert calls == (
            [
                "release",
                "upload",
                "--repo",
                "example/fixture",
                "--",
                "v1.2.3",
                "assist-live.zip",
                "assist-live.zip.sha256",
            ]
            if success
            else []
        )


@pytest.mark.parametrize(
    ("file", "job", "field", "value"),
    [
        ("release-please.yml", "release-please", "needs", None),
        ("release-please.yml", "release-please", "if", "${{ always() }}"),
        ("release-artifacts.yml", "archive", "continue-on-error", True),
        ("release-please.yml", "archive", "if", None),
    ],
)
def test_release_publisher_rejects_dependency_bypass(
    release_root, file, job, field, value
):
    from tools.check_ci import check_release_publisher

    path = release_root / WORKFLOWS / file
    workflow = yaml.safe_load(path.read_text())
    job_config = workflow["jobs"][job]
    if value is None:
        job_config.pop(field)
    else:
        job_config[field] = value
    path.write_text(yaml.safe_dump(workflow))
    with pytest.raises(ValueError, match="^release publisher dependency$"):
        check_release_publisher(release_root)
