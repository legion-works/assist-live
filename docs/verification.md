# Verification record

## Package metadata

Date: 2026-10-24 (UTC).
The source is [PyPI metadata for HA 2026.10.3](https://pypi.org/pypi/homeassistant/2026.10.3/json), field `info.requires_python`.
The fetched value is `>=3.14.2`.
The project uses `requires-python = ">=3.14.2"` and `.python-version` value `3.14.2`.
No HA or unpublished client package is a bootstrap dependency.

The [HACS manifest documentation](https://www.hacs.xyz/docs/publish/start/#hacsjson) lists the `name` and `homeassistant` keys.
It does not list `render_readme`, so this bootstrap does not include that key.
The package is not in the repository root, so it does not set `content_in_root`.

## Package boundary tests

Date: 2026-10-24 (UTC).
The standalone command ran before the project had metadata:

```sh
cd "$WORKSPACE/assist-live"
uv run --no-project --with pytest pytest tests/test_package.py -q
```

Result:

```text
E       FileNotFoundError: [Errno 2] No such file or directory: 'custom_components/assist_live/manifest.json'
1 failed in 0.04s
```

The public-tree tests also ran before the checker was available.
Result: `29 failed in 0.41s`, with missing checker and `ModuleNotFoundError: No module named 'tools'` failures.

## Git boundary

Date: 2026-10-24 (UTC).
An ancestor check ran before `git init -b main`.
Result: `PASS no Git ancestor`.
The repository-root check ran after initialization:

```sh
test "$(git rev-parse --show-toplevel)" = "$(pwd -P)" && printf 'PASS own Git root\n'
```

Result: `PASS own Git root`.
At initialization, the repository had 0 commits and no remote. No publication occurred.

## Bootstrap validation

Date: 2026-10-24 (UTC).
The mandatory bootstrap command ran from `$WORKSPACE/assist-live`:

```sh
uv sync --locked && uv run pytest tests/test_package.py -q && uv run python tools/check_bootstrap.py
```

Result lines:

```text
Resolved 7 packages in 1ms
Checked 5 packages in 0.13ms
1 passed in 0.01s
PASS integration bootstrap
```

The checker tests ran after the package check:

```sh
uv run pytest tests/test_public_tree.py -q
uv run pytest tests/test_package.py tests/test_public_tree.py -q
```

Result lines:

```text
35 passed in 1.42s
36 passed in 1.39s
```

The format and lint gates ran from the same root:

```sh
uvx ruff format --check .
uvx ruff check .
```

Result lines:

```text
18 files already formatted
All checks passed!
```

The STE checker ran on each of the 12 Markdown files in the repository.
Each file has remaining finding count `0` and exit code `0`.
The command for each file was:

```sh
python3 "$STE_CHECK" "$FILE"
```

Here, `STE_CHECK` is the external ASD-STE100 checker.

The public-tree gate ran with the operator's external denylist:

```sh
uv run python tools/check_public_tree.py --history --root . --private-denylist "$PRIVATE_DENYLIST"
```

Result lines:

```text
PASS own Git root
PASS history secrets commits=0
PASS public data matches=0
```

A different check used `git ls-files -co --exclude-standard` and case-insensitive literal searches for each denylist entry.
It also examined private path prefixes and RFC 1918 addresses.
Result lines:

```text
files=28 denylist=0 private_path=0 rfc1918=0
PASS independent publishable-file self-scan
```

A temporary Git fixture used one actual external-denylist entry in a temporary file.
The checker accepted the baseline, rejected the mutation with `denylist=1`, and accepted the fixture after file removal.
The output contained only counts and object identifiers.
The fixture did not go into this repository.

```text
PASS mutation baseline exit=0
PASS mutation rejected exit=1
FAIL public data objects=1 matches=1
PASS mutation removal exit=0
```

## Static analysis baseline

Date: 2026-10-24 (UTC).
A static analysis snapshot examines the repository root.
Its snapshot was `FRESH`, with authoritative diagnostics for 6 of 6 Python files.
Its first full report had 4 errors and 0 warnings:

```text
config_flow.py:3: Import "homeassistant" could not be resolved [Pyright]
config_flow.py:4: Import "homeassistant.data_entry_flow" could not be resolved [Pyright]
config_flow.py:7: Incorrect keyword arguments for __init_subclass__ method [Pyright]
config_flow.py:7: No parameter named "domain" [Pyright]
```

The project environment intentionally contains pytest only, not HA.
CI must add the HA type environment before these diagnostics can give a clean result.
This is `not a passing type check`.

After the stock HA correction below, the last snapshot has 3 errors and 0 warnings:

```text
config_flow.py:3: Import "homeassistant" could not be resolved [Pyright]
config_flow.py:6: Incorrect keyword arguments for __init_subclass__ method [Pyright]
config_flow.py:6: No parameter named "domain" [Pyright]
```

## Stock HA import and type checks

Date: 2026-10-24 (UTC).
Temporary HA and mypy environments check the package without project dependency changes.
The import command was:

```sh
UV_LINK_MODE=copy uv run --no-project --python 3.14 --with homeassistant==2026.10.3 python -c "import custom_components.assist_live, custom_components.assist_live.config_flow as f; print('import ok', f.__name__)"
```

Result: `import ok custom_components.assist_live.config_flow`.

The first mypy command used `--ignore-missing-imports=False`.
The tool rejected that flag:

```text
mypy: error: argument --ignore-missing-imports: ignored explicit argument 'False'
```

The corrected command keeps missing-import checks active by default:

```sh
UV_LINK_MODE=copy uv run --no-project --python 3.14 --with homeassistant==2026.10.3 --with mypy mypy custom_components/assist_live
```

The first check found two errors in the config flow type.
HA uses `config_entries.ConfigFlowResult`, not `data_entry_flow.FlowResult`, for `async_step_user`.
The method uses the HA config-entry type.
After that correction, the two commands ran again with these results:

```text
import ok custom_components.assist_live.config_flow
Success: no issues found in 2 source files
```

The stock HA check does not replace integrated type tooling and HA runtime tests.

## Public-tree checker contract

The checker uses the publishable worktree list from `git ls-files -co --exclude-standard`.
It does not include ignored untracked files. It always examines indexed files, also when ignore rules name them.
With `--history`, it also examines each blob and path in each reachable commit and all commit metadata.
It rejects symlinks and submodule entries rather than follow data external to the checked tree.

The denylist is external to Git. Output contains counts and object IDs only.
The checker rejects private address ranges, ULA addresses, private user paths, unlicensed audio, and unknown binary data.
It accepts documentation-range IPv4 addresses and loopback examples.
Audio must have an explicit approved SHA-256 hash, also if its bytes decode as text.

The checker always calls `gitleaks git` for `--history`, also when there are no commits.
A missing tool or a nonzero scanner exit stops the gate.
No commits gives an explicit `commits=0` result, not a claim that history contains examined commits.
Shallow history stops the gate because it cannot prove a complete history check.
The integration extends the default Gitleaks rules and has no exemptions.

## Deferred checks

CI includes the HA test harness, strict type checks, and mandatory HACS validation.
Local HACS validation cannot run without GitHub credentials and a published repository.
Stock hassfest validation below uses no project dependency changes.
The bootstrap config flow aborts and makes no config entry.
No runtime, hardware, cloud, release, or Marketplace acceptance result follows from these checks.

## Metadata and privacy validation

Date: 2026-10-24 (UTC).
Validation examines manifest order, config steps, IPv4 punctuation, private paths, and nested-repository detection.
The package is experimental and aborts setup.

The manifest uses `domain`, `name`, then alphabetical keys.
The English strings contain a `user` step with a title and description that state the bootstrap limit.
The bootstrap checker checks that order and those strings.
A named step documents the `async_step_user` entry point more clearly than an empty `step` object.
It does not make setup available.

The IPv4 check accepts a period after an address but not a continuation with a digit group.
Version strings `2026.10.3` and `1.10.0.0` have no finding.
The path check finds user paths with no last separator.
The Git-root check rejects a root with a `.git` entry in a parent directory.

### Regression results

The selected tests ran before production changes:

```sh
uv run pytest tests/test_public_tree.py -q --tb=short -k 'hassfest_metadata or before_period or versions_and_digit or without_trailing_separator or inside_another_repository'
```

RED lines, with synthetic address and path values not shown:

```text
test_shipped_hassfest_metadata_shape: At index 5 diff: 'issue_tracker' != 'integration_type'
test_bootstrap_rejects_hassfest_metadata_regressions: assert 'manifest key order' in []
test_bootstrap_rejects_hassfest_metadata_regressions: assert 'config flow steps' in []
test_private_ipv4_before_period_is_rejected: assert 0 == 1
test_bootstrap_rejects_private_address_before_period: assert 'public data README.md' in []
test_private_path_without_trailing_separator_is_rejected: assert 0 == 1
test_repository_inside_another_repository_is_rejected: Failed: DID NOT RAISE ValueError
21 failed, 4 passed, 35 deselected in 1.80s
```

The same command after the repairs gave:

```text
25 passed, 35 deselected in 1.68s
```

The complete mandatory command sequence ran from `$WORKSPACE/assist-live`:

```sh
uv sync --locked && uv run pytest tests/test_package.py -q && uv run python tools/check_bootstrap.py
uv run pytest tests/test_public_tree.py -q
uv run pytest tests/test_package.py tests/test_public_tree.py -q
uv run python tools/check_public_tree.py --history --root . --private-denylist "$PRIVATE_DENYLIST"
uvx ruff format --check .
uvx ruff check .
```

Result lines:

```text
Resolved 7 packages in 0.99ms
Checked 5 packages in 0.08ms
1 passed in 0.00s
PASS integration bootstrap
60 passed in 2.38s
61 passed in 2.21s
PASS own Git root
PASS history secrets commits=0
PASS public data matches=0
18 files already formatted
All checks passed!
```

### Hassfest validation

The validator source came from the `home-assistant/core` tag `2026.10.3` archive.
`HASSFEST_ROOT` below is the temporary directory with that tag's `script` package.
The method uses the stock validator and stock HA in a temporary environment.
It does not skip plugins or change validator source.

The first run stopped on an upstream import:

```text
ModuleNotFoundError: No module named 'infrared_protocols'
```

The stock infrared manifest pins `infrared-protocols==10.1.0`.
That package satisfies the validator's device-class import.
The last command was:

```sh
cd "$HASSFEST_ROOT"
UV_LINK_MODE=copy uv run --no-project --python 3.14 --with homeassistant==2026.10.3 --with infrared-protocols==10.1.0 --with pipdeptree==4.2.5 --with tqdm==4.70.1 --with ruff python -m script.hassfest --action validate --integration-path "$WORKSPACE/assist-live/custom_components/assist_live"
```

Result:

```text
Integrations: 1
Invalid integrations: 0
```

All 23 integration plugins ran. The empty `codeowners` list is correct for this hassfest schema.
HACS validation is a different future check.
No HA, validator, or mypy dependency went into `pyproject.toml` or `uv.lock`.

### Privacy and static analysis checks

The different publishable-file check used literal denylist searches and a different address-check implementation.
It gave:

```text
PASS own Git root
files=28 denylist=0 private_path=0 rfc1918=0
PASS independent publishable-file self-scan
```

A static analysis snapshot is `FRESH`, with authoritative reports for 6 of 6 Python files.
It has the same 3 HA-environment errors and 0 warnings recorded above.
The HA type environment is not part of bootstrap. This is `not a passing type check`.

The ASD-STE100 checker ran on each of the 12 public Markdown files.
Each file has 0 findings and exit code 0.
The command for each file was `python3 "$STE_CHECK" "$FILE"`, as specified above.

## HA minimum and portable package tests

Date: 2026-10-24 (UTC).
The Unix-path expression rejects local user paths but accepts the two public URL test inputs.
The four no-trailing-separator tests continue to reject private paths.

The project selects HA `2026.10.1` as the HACS minimum for the planned version matrix.
The bootstrap checker rejects the former `2026.10.0` minimum.
The design marks the HA minimum, `integration_type`, and `iot_class` as project decisions, not frozen-spec requirements.
The package test resolves its root from `Path(__file__).resolve().parents[1]` and checks the package boundary.

### Test-first results

The two URL tests and the minimum-version mutation ran before production changes:

```sh
uv run pytest tests/test_public_tree.py -q --tb=short -k 'public_urls_are_not_private_user_paths or untested_ha_minimum'
```

RED result lines:

```text
test_public_urls_are_not_private_user_paths: AssertionError: assert not Counter({'private_path': 1})
test_bootstrap_rejects_untested_ha_minimum: assert 'HACS metadata' in ['public data tests/test_public_tree.py']
3 failed, 60 deselected in 0.06s
```

The subdirectory command also ran before the path correction:

```sh
cd "$WORKSPACE/assist-live/tests"
uv run pytest test_package.py -q --tb=short
```

```text
E   FileNotFoundError: [Errno 2] No such file or directory: 'custom_components/assist_live/manifest.json'
1 failed in 0.02s
```

### Package validation

From `$WORKSPACE/assist-live`:

```sh
uv run pytest tests/test_package.py tests/test_public_tree.py -q
uv run python tools/check_bootstrap.py
uv run python tools/check_public_tree.py --history --root . --private-denylist "$PRIVATE_DENYLIST"
uvx ruff format --check .
uvx ruff check .
python3 "$STE_CHECK" docs/design.md
```

Result lines:

```text
64 passed in 1.53s
PASS integration bootstrap
PASS own Git root
PASS history secrets commits=0
PASS public data matches=0
18 files already formatted
All checks passed!
```

The design STE check has 0 findings and exit code 0.
From `$WORKSPACE/assist-live/tests`:

```sh
uv run pytest test_package.py -q
```

```text
1 passed in 0.00s
```

A static analysis result is `FRESH` and has the same 3 HA-environment errors and 0 warnings recorded above.
The HA type environment is not part of bootstrap. This is `not a passing type check`.

## Checker maintenance

The bootstrap checker uses constant HACS metadata, manifest fields, and Python minimum values.
CI must update the checker and its tests in the same change when it changes those values.

## Review of all three repositories

Date: 2026-10-24 (UTC).

The review examined the `assist-live`, `assist-live-server`, and `assist-live-esphome` bootstrap repositories.
It checked cross-repository contracts, convention drift, comment and prose hygiene, and privacy across Git history.
Result: the verification records held process notes, and the server documents did not follow the shared conventions.
This record uses public project state and topic headings.
The checker maintenance rule names the metadata constraints.
The repository's document set and runtime code did not change.

## Current bootstrap checks

Date: 2026-10-24 (UTC).
Commands from `$WORKSPACE/assist-live`:

```sh
uv sync --locked && uv run pytest tests/test_package.py -q && uv run python tools/check_bootstrap.py
uv run pytest tests/test_public_tree.py -q
uv run pytest tests/test_package.py tests/test_public_tree.py -q
uvx ruff format --check .
uvx ruff check .
uv run --project "$WORKSPACE/assist-live" python "$WORKSPACE/assist-live/tools/check_public_tree.py" --history --root . --private-denylist "$PRIVATE_DENYLIST"
```

Result lines:

```text
Resolved 7 packages in 1ms
Checked 5 packages in 0.06ms
1 passed in 0.00s
PASS integration bootstrap
63 passed in 1.42s
64 passed in 1.43s
18 files already formatted
All checks passed!
PASS own Git root
PASS history secrets commits=1
PASS public data matches=0
```

The earlier `commits=0` results are the empty-history baseline at initialization.
The current history check examines the bootstrap commit also.

## CI and local checks

Date: 2026-10-24 (UTC).
The single mandatory GitHub check is `ci-complete`.
Repository administrators must select this check in branch protection after publication.
Its dependencies are `lint`, `typecheck`, `unit`, `ha`, `hassfest`, `hacs`, and `secrets`.
It runs with `if: always()` and rejects each result other than `success`.

Each HA matrix member must supply a `success` output.
A missing or skipped member gives a failure, regardless of the matrix `job` result.
The GitHub runner ignores empty `job` outputs, so each member supplies only its own output.
Source: `actions/runner`, `src/Runner.Worker/JobExtension.cs`, `job` output analysis.

The HA matrix runs all of `tests/` on the two selected versions.
The TTS lookup and voice-option contract files are not in the repository at this time.
The same matrix will run them when the runtime implementation adds them.
No result here proves that those contracts are satisfactory.

The local `task check` runs the current HA member, Ruff, strict mypy, all tests, and the bootstrap and CI checkers.
It also runs the public-tree checker with history.
Set `PRIVATE_DENYLIST` to an external, nonempty private denylist before this command.
Do not commit that file.
Use `task ha-minimum` for the other HA member.

Use `task hassfest` and `task hacs` for the official container checks.
The HACS container uses `GITHUB_TOKEN` and `GITHUB_REPOSITORY`.
Use `task secrets` for Gitleaks history and file checks.
Use `actionlint` for workflow syntax checks.

The local `task package-check` examines the manifest and HACS fields for this package shape.
It also checks the package files and English config-flow strings.
It is not remote Marketplace validation or HACS-default acceptance.
Strict mypy checks `custom_components/assist_live` and `tools/` without import suppression.
The development environment includes HA imports from the installed package.

### HA test dependency sources

PyPI release metadata gives these mappings:

| Test package | HA requirement | Python requirement |
| --- | --- | --- |
| `pytest-homeassistant-custom-component==0.13.372` | `homeassistant==2026.10.1` | `>=3.14` |
| `pytest-homeassistant-custom-component==0.13.374` | `homeassistant==2026.10.3` | `>=3.14` |

Sources:

- <https://pypi.org/pypi/pytest-homeassistant-custom-component/0.13.372/json>
- <https://pypi.org/pypi/pytest-homeassistant-custom-component/0.13.374/json>

HA itself specifies Python `>=3.14.2`.
The Python floor and `.python-version` stay unchanged.
The development group pins `ruff==0.17.2`, `mypy==2.4.0`, `PyYAML==6.0.3`, and `types-PyYAML==6.0.12.20260906`.
Their PyPI `info.requires_python` values, in the same order, are `>=3.7`, `>=3.10`, `>=3.8`, and `>=3.10`.
The Ruff target is `py314` with rules `E`, `F`, `W`, `I`, `B`, and `UP`.
All rule sets stay active.

### GitHub Actions sources and pins

The GitHub REST tag data gave these commit IDs on 2026-10-24:

| Action | Tag | Commit |
| --- | --- | --- |
| `actions/checkout` | `v4.2.2` | `11bd71901bbe5b1630ceea73d27597364c9af683` |
| `astral-sh/setup-uv` | `v6.8.0` | `d0cc045d04ccac9d8b7881df0226f9e82c39688e` |
| `hacs/action` | `22.5.0` | `d556e736723344f83838d08488c983a15381059a` |
| `googleapis/release-please-action` | `v4.3.0` | `c2a5a2bd6a758a0937f1ddb1e8950609867ed15c` |

For each row, the source command is `gh api repos/OWNER/REPOSITORY/git/ref/tags/TAG`.
Each tag points directly to a commit, not an annotated tag.
The GitHub Actions definitions at these commits supply the inputs used in the workflows.

The only `home-assistant/actions` release tag, `1.0.0`, has no usable `hassfest/action.yml`.
The workflow pins the official `master` commit `cd6f3635a740c84d8a14f6121a90068b8ece6bf6`.
Sources: `gh api repos/home-assistant/actions/commits/master` and that commit's `hassfest/action.yml`.
The comment states the source branch and date, not an invented version.

This composite GitHub Actions step runs the moving image `ghcr.io/home-assistant/hassfest`.
The HACS GitHub Actions step also runs a moving image, `ghcr.io/hacs/action:main`.
The GitHub Actions SHAs do not pin these two image contents.

The HACS step ignores the `brands` check.
That check gives a failure if `custom_components/assist_live/brand/icon.png` and an entry in the Home Assistant brands repository are not available.
The project has no brand image at this time.
Source: `custom_components/hacs/validate/brands.py` in `hacs/integration`.

When the project adds a brand image that it owns, remove the ignore entry.
All other HACS checks stay mandatory.
If the repository has no description, the `description` check gives a failure.
If the repository has no topic, the `topics` check gives a failure.

Local validator image digests were:

```text
ghcr.io/home-assistant/hassfest@sha256:ac7d08c82d8b583ff7dc356faf993d08650cfc3015087cace566d65827a04c85
ghcr.io/hacs/action@sha256:187499a09c5d41f9f0d42ff80d203ed87b974c028290140913b61e005fb0aab2
```

The Gitleaks image uses the pin `zricethezav/gitleaks:v8.30.0@sha256:691af3c7c5a48b16f187ce3446d5f194838f91238f27270ed36eef6359a574d9`.
Source: `docker pull zricethezav/gitleaks:v8.30.0` and `docker image inspect`.
The Gitleaks configuration extends the default rules without path exemptions.
`Renovate` groups GitHub Actions and Python updates and pins GitHub Actions and image digests.
It runs each Monday before 06:00 UTC.
Automerge is off.

### Release authorization

The two release workflows run only from `workflow_dispatch`.
Their first step stops with a failure unless `vars.ASSIST_LIVE_RELEASES_APPROVED == 'true'`.
`ASSIST_LIVE_RELEASES_APPROVED` is not set.
The operator sets it only after publication approval and release authorization.
Only the release-please `job` has write permissions, for release proposals and releases.
Its manifest starts at `0.0.0`.

The archive workflow checks an archive in runner temporary storage and uploads nothing.
No push, release, or publication command ran during these checks.

### CI test-first result

Command from `$WORKSPACE/assist-live`:

```sh
uv run pytest tests/test_ci.py -q
```

Initial result before the CI checker was in the repository:

```text
E       ModuleNotFoundError: No module named 'tools.check_ci'
1 failed in 0.01s
```

The project metadata stayed unchanged for this test.

### Official validators

Commands from `$WORKSPACE/assist-live`:

```sh
docker run --rm -v "$PWD":/github/workspace ghcr.io/home-assistant/hassfest
docker run --rm -e INPUT_CATEGORY=integration -e GITHUB_REPOSITORY=legion-works/assist-live -v "$PWD":/github/workspace ghcr.io/hacs/action:main
```

Hassfest result:

```text
Integrations: 1
Invalid integrations: 0
```

No manifest change was necessary. The empty `codeowners` list was satisfactory.
The local HACS command stopped before validation:

```text
::ERROR:: No GitHub token found, use env GITHUB_TOKEN to set this.
```

HACS validation did not run locally: a token and a published repository are necessary.
CI runs it after publication, without exemptions or a skip condition.
This record makes no HACS acceptance claim.

### Local CI results

Date: 2026-10-24 (UTC).
Commands from `$WORKSPACE/assist-live`, with `PRIVATE_DENYLIST` set:

```sh
uv run pytest tests/test_ci.py -q && task check && task package-check && gitleaks dir . --redact --exit-code 1
actionlint
uv run --no-project --python 3.14.2 --with homeassistant==2026.10.1 --with pytest-homeassistant-custom-component==0.13.372 --with PyYAML==6.0.3 pytest tests/ -q
```

Result lines:

```text
14 passed in 0.33s
22 files already formatted
All checks passed!
Success: no issues found in 6 source files
78 passed in 2.43s
PASS integration bootstrap
PASS CI
PASS own Git root
PASS history secrets commits=2
PASS public data matches=0
PASS packaging (local check, not Marketplace or HACS-default acceptance)
INF no leaks found
PASS actionlint
78 passed in 2.47s
```

`actionlint` gave no diagnostics.
The last test result is the HA `2026.10.1` environment.
The locked development environment uses HA `2026.10.3` and test package `0.13.374`.
All 64 earlier tests stay unchanged and are part of each complete run.
The HA plugin test makes sure that pytest loads the HA test harness.

Static analysis reports no errors or warnings after selection of `.venv` in the Pyright configuration.
No import suppression is necessary.

Tests parse the workflow and make temporary copies with two changes:

- Remove `if: always()` from `ci-complete`.
- Remove `ha` from its `needs` list.

The CI checker rejects each copy with exit code `1`.
More tests reject a weakened `ci-complete` command and a missing matrix member.
The `ci-complete` simulation gave:

```text
no-always exit=1 FAIL CI completion condition
missing-needs exit=1 FAIL CI completion dependencies
HA minimum=success: PASS
HA minimum=skipped: FAIL
HA minimum=failure: FAIL
HA minimum=cancelled: FAIL
unit=success: PASS
unit=skipped: FAIL
unit=failure: FAIL
unit=cancelled: FAIL
PASS completion mutations and result simulation
```

The public-tree check reports 0 private-data findings in files and history.
A different literal search reports 0 denylist findings and 0 RFC 1918 addresses.
It reports one deliberate public URL test vector with the user-path substring.
The context-aware public-tree check accepts this vector.
The ASD-STE100 checker reports 0 findings for this file and the pull request template.

## Publication

Date: 2026-10-24 (UTC).

The project published three public repositories in the `legion-works` organization:

| Repository | First published revision | Visibility |
|---|---|---|
| `legion-works/assist-live` | `6422737` | `PUBLIC` |
| `legion-works/assist-live-server` | `df74b48` | `PUBLIC` |
| `legion-works/assist-live-esphome` | `4007354` | `PUBLIC` |

Checks on each repository before publication:

```sh
test "$(git rev-parse --show-toplevel)" = "$(pwd -P)"
task check
gitleaks dir . --redact --exit-code 1
gitleaks git . --redact --exit-code 1
uv run --project "$WORKSPACE/assist-live" python "$WORKSPACE/assist-live/tools/check_public_tree.py" --history --root . --private-denylist "$PRIVATE_DENYLIST"
git diff --check
git diff --cached --check
```

```text
PASS own Git root
no leaks found
PASS history secrets
PASS public data matches=0
```

Each repository has a description and topics, because the HACS `description` and `topics` checks use them.
The project publishes only `main`.

### First hosted CI runs

```sh
gh run view RUN_ID --repo legion-works/REPOSITORY --json conclusion,headSha,jobs
```

| Repository | Run | Revision | Result |
|---|---|---|---|
| `assist-live-server` | `40121627999` | `df74b48` | `success` |
| `assist-live` | `40121617665` | `6422737` | `failure` |
| `assist-live-esphome` | `40121638839` | `4007354` | `failure` |

In `assist-live`, the `unit` CI task and the two HA CI tasks each gave `16 failed, 62 passed`.
Each failure printed `FAIL history secrets missing_tool=1`.
The public-tree checker tests run Gitleaks, and hosted runners do not include it.
A local run without Gitleaks on the `PATH` gave the same `16 failed, 62 passed`.
These CI tasks install the pinned Gitleaks release at this time and check its SHA-256.

In `assist-live-esphome`, a Python 3.12 archive probe identified a source file as an archive.
The `assist-live-esphome` verification record gives the cause and the repair.

### CI runs after the repairs

| Repository | Run | Revision | Result |
|---|---|---|---|
| `assist-live` | `40124434376` | `135e98d` | `success` |
| `assist-live-esphome` | `40124438901` | `e4ef10f` | `success` |

In `assist-live`, these CI tasks gave `success`: `lint`, `typecheck`, `unit`, `HA 2026.10.1`, `HA 2026.10.3`, `hassfest`, `hacs`, `secrets`, and `ci-complete`.
The `hacs` CI task ran the hosted HACS validation with the `brands` check ignored.
In `assist-live-esphome`, `checks`, `compile (2026.10.0)`, and `ci-complete` gave `success`.

```sh
gh repo view legion-works/REPOSITORY --json nameWithOwner,visibility
```

```text
legion-works/assist-live PUBLIC
legion-works/assist-live-server PUBLIC
legion-works/assist-live-esphome PUBLIC
```

The release workflows stop unless the `ASSIST_LIVE_RELEASES_APPROVED` repository setting is `true`.
That setting is not set at this time.

## Corpus contract

Date: 2026-10-24.

The corpus tooling uses only the Python standard library.
No new package or external executable is necessary.
Tests make temporary WAV files with no voice.
They test a complete 650-record fixture, license and consent checks, partitions, sample limits, hashes, path safety, and freeze changes.
The temporary files do not supply human voice results.

The test-first command was:

```sh
uv run pytest tests/test_corpus.py -q
```

The initial result was:

```text
E       ModuleNotFoundError: No module named 'tools.corpus'
1 failed in 0.25s
```

After implementation, the same command gave:

```text
93 passed in 4.32s
```

The pause-interval test calculates two-sided Clopper-Pearson 95% limits with the standard library.
The maximum limit is 8.5176053% for 3 cuts in 100 samples and 5.6183548% for 9 cuts in 300 samples.
Only 0 or 1 cut satisfies the two limits at 100 samples.
The held-out pause experiment uses 300 samples selected before the experiment.
See [Corpus contract](testing/corpus.md) for the schema, commands, and arithmetic.

## Corpus supply

Date: 2026-10-24.

```text
BLOCKED corpus supply: no human recordings at this time
```

The P0 baseline and P1 acceptance stay blocked until an approved human corpus is available.
The committed human and synthetic input files each contain 0 rows.
The digest file records the empty metadata state, not corpus acceptance.
No dataset import, synthetic voice generation, or human recording occurred.
The operator must select and give approval for the corpus source.
Signed consent records and audio must stay external to Git.

With `CORPUS_AUDIO` set to an empty external directory, this command gives exit status 1:

```sh
uv run python tools/corpus.py check --labels tests/data/labels.jsonl --audio-root "$CORPUS_AUDIO" --synthetic tests/data/synthetic.jsonl --licenses tests/data/LICENSES.json --consent tests/data/consent-index.json --freeze tests/data/corpus.sha256
```

```text
FAIL held_out replay count 0 < 200
FAIL held_out replay speakers 0 < 10
FAIL held_out pause count 0 < 300
FAIL held_out pause speakers 0 < 10
FAIL held_out prefix count 0 < 30
FAIL tuning replay count 0 < 50
FAIL tuning pause count 0 < 100
FAIL tuning prefix count 0 < 30
```

The command does not change the digest file on failure.
The temporary complete-corpus test checks the three success lines and checks that `--verify-freeze` does not change the digest file.

## Corpus tooling checks

Date: 2026-10-24.

From `$WORKSPACE/assist-live`, the local gate was:

```sh
PRIVATE_DENYLIST="$PRIVATE_DENYLIST" task check
```

```text
26 files already formatted
All checks passed!
Success: no issues found in 7 source files
171 passed in 11.80s
PASS integration bootstrap
PASS CI
PASS own Git root
PASS history secrets commits=6
PASS public data matches=0
```

The CI-version test commands were:

```sh
uv run --no-project --python 3.14.2 --with "homeassistant==2026.10.1" --with "pytest-homeassistant-custom-component==0.13.372" --with PyYAML==6.0.3 pytest tests/ -q
uv run --no-project --python 3.14.2 --with "homeassistant==2026.10.3" --with "pytest-homeassistant-custom-component==0.13.374" --with PyYAML==6.0.3 pytest tests/ -q
```

```text
171 passed in 11.49s
171 passed in 11.64s
```

The publication-file self-scan gave these counts:

```text
self-scan denylist=0 host_paths=1 rfc1918=0
```

The one host-path literal is a pre-existing public-URL test vector in the privacy checker tests.
The public-tree checker gave `PASS public data matches=0`.
No new external executable is necessary for the corpus tests or tool.

## Pipeline public interface

Date: 2026-10-24.

The initial test-first command from `$WORKSPACE/assist-live` was:

```sh
uv run pytest tests/test_pipeline_contract.py -q
```

```text
E       ModuleNotFoundError: No module named 'tools.probe_pipelines'
1 failed in 0.43s
```

The public-interface criterion is the component `__all__` export.
HA `2026.10.3` exports `async_create_default_pipeline` and `async_update_pipeline`.
The [pipeline report](research/q2-pipelines.md) gives the signatures, side effects, automatic setup sequence, and manual fallback.
The contract test checks each export and signature on the two HA versions in CI.

The HA harness checks creation, selected voice, changed engines, stable IDs, duplicate creation, and creation refusal.
It also checks two test-only satellites through their select entities.
The integration does not supply the duplicate-selection repair at this time.

The live command used explicit `--url`, `--token-file`, `--stt-engine`, `--tts-engine`, and `--tts-voice` arguments:

```sh
uv run python tools/probe_pipelines.py --url "$HA_TEST_URL" --token-file "$HA_TEST_TOKEN_FILE" --stt-engine "$HA_TEST_STT" --tts-engine "$HA_TEST_TTS" --tts-voice "$HA_TEST_VOICE"
```

The target was an isolated HA `2026.10.3` instance with an offline test provider.
The probe checked a non-null voice through creation, read, update, and read.
It did not run audio synthesis or use a debug endpoint.

```text
PASS live HA 2026.10.3 pipeline create/get/update with non-null voice
PASS cleanup: two probe pipelines deleted; pipeline IDs and preferred unchanged
```

An initial live run used the incorrect `pipeline` key for read and delete.
The correct public WebSocket key is `pipeline_id`.
The probe removed the one pipeline from that run and checked the list again:

```text
PASS initial probe pipeline removed; no probe pipelines remain
```

The WebSocket update schema accepts only the complete pipeline fields, not only the changed fields.
The corrected probe uses that schema.
The in-process update function accepts keyword updates.
The live probe is the preference and cleanup oracle.
HA does not export a preferred-pipeline getter through `__all__`.
Device trial not run: no test device at this time.

## Pipeline test dependencies

Date: 2026-10-24.

The HA wheel does not include all component requirements.
The first harness run found `ModuleNotFoundError` for `hassil` and `mutagen`.
The development group and CI use the requirements from these component manifests:

| Component | Requirement pins in HA 2026.10.1 and 2026.10.3 |
|---|---|
| `conversation` | `gazetteer-matcher==1.1.0`, `hassil==3.12.1`, `home-assistant-intents==2026.10.6` |
| `tts` | `mutagen==1.48.1` |
| `ffmpeg` | `ha-ffmpeg==3.2.2` |
| `assist_pipeline` | `pymicro-vad==1.0.1`, `pyspeex-noise==1.0.2` |

The manifests have the same pins on the two HA versions.
The transitive components `http`, `intent`, `llm`, `stt`, and `wake_word` have no more requirements in these versions.
Source URLs, accessed 2026-10-24:

- [HA 2026.10.1 component manifests](https://github.com/home-assistant/core/tree/2026.10.1/homeassistant/components).
- [HA 2026.10.3 component manifests](https://github.com/home-assistant/core/tree/2026.10.3/homeassistant/components).
- [pymicro-vad 1.0.1 package metadata](https://pypi.org/pypi/pymicro-vad/1.0.1/json).
- [pyspeex-noise 1.0.2 package metadata](https://pypi.org/pypi/pyspeex-noise/1.0.2/json).

The two compiled packages do not have CPython 3.14 Linux wheels on PyPI.
The `pymicro-vad` wheel list ends at CPython 3.12.
The `pyspeex-noise` release has only a source archive.
The lock file records the source archives and SHA-256 hashes:

```text
pymicro_vad-1.0.1.tar.gz
60e0508b338b694c7ad71c633c0da6fcd2678a88abb8e948b80fa68934965111
pyspeex_noise-1.0.2.tar.gz
56a888ca2ef7fdea2316aa7fad3636d2fcf5f4450f3a0db58caa7c10a614b254
```

The source archives use `setuptools`, `pybind11`, and a C++17 compiler.
Their `setup.py` files use `Pybind11Extension` with `language="c++"` and `cxx_std=17`.
They do not call `make` or `cmake`.
The initial local source build and dependency sync took 29.052 seconds.
The CI tasks check `gcc --version` and `g++ --version` before dependency setup.
The [GitHub runner image toolchain](https://github.com/actions/runner-images/blob/main/images/ubuntu/Ubuntu2404-Readme.md) supplies those compilers.

An FFmpeg executable and audio conversion are not necessary for these tests.
HA `ffmpeg/__init__.py:58-69,119-133` does not refuse setup when the version query gives `None`.
The fixture replaces only the external FFmpeg version query, not HA imports or pipeline behavior.
The fixture also initializes `homeassistant` before `conversation` to load the exposed-entity configuration.

HA `http/server.py:290` uses a string key and causes an `aiohttp` `NotAppKeyWarning`.
HA `pyproject.toml:457-468` does not promote this warning to an error, but this project does.
The fixture asserts this warning only around HTTP setup with `pytest.warns`.
The assertion must stop the test if HA removes the warning. No global warning filter changes.

The harness does not open a WebSocket because HA HTTP authentication causes a different, once-per-key request warning.
The live instance supplies the WebSocket results.

## Pipeline checks

Date: 2026-10-24.

From `$WORKSPACE/assist-live`, the contract command was:

```sh
uv run pytest tests/test_pipeline_contract.py -q && uv run python tools/probe_pipelines.py --check --report docs/research/q2-pipelines.md
```

```text
7 passed in 0.44s
PASS Q2 pipeline contract
```

The repository gate was:

```sh
UV_LINK_MODE=copy PRIVATE_DENYLIST="$PRIVATE_DENYLIST" task check
```

```text
29 files already formatted
All checks passed!
Success: no issues found in 8 source files
180 passed in 7.20s
PASS integration bootstrap
PASS CI
PASS own Git root
PASS history secrets commits=7
PASS public data matches=0
```

The CI-version commands were:

```sh
UV_LINK_MODE=copy uv run --no-project --python 3.14.2 --with "homeassistant==2026.10.1" --with "pytest-homeassistant-custom-component==0.13.372" --with PyYAML==6.0.3 --with "gazetteer-matcher==1.1.0" --with "ha-ffmpeg==3.2.2" --with "hassil==3.12.1" --with "home-assistant-intents==2026.10.6" --with "mutagen==1.48.1" --with "pymicro-vad==1.0.1" --with "pyspeex-noise==1.0.2" pytest tests/ -q
UV_LINK_MODE=copy uv run --no-project --python 3.14.2 --with "homeassistant==2026.10.3" --with "pytest-homeassistant-custom-component==0.13.374" --with PyYAML==6.0.3 --with "gazetteer-matcher==1.1.0" --with "ha-ffmpeg==3.2.2" --with "hassil==3.12.1" --with "home-assistant-intents==2026.10.6" --with "mutagen==1.48.1" --with "pymicro-vad==1.0.1" --with "pyspeex-noise==1.0.2" pytest tests/ -q
```

```text
180 passed in 12.70s
180 passed in 10.15s
```

The workflow syntax check `actionlint .github/workflows/ci.yml` had no output and exit code 0.
The ASD-STE100 checker had 0 findings for each changed Markdown file.
The Python and YAML language servers gave 0 errors and 0 warnings.
The Markdown, TOML, and lock files have no language-server diagnostic source.
The formatter, tests, and public-tree checker examine those files.

The publication-file self-scan gave these counts:

```text
self-scan denylist=0 host_paths=1 rfc1918=0
```

The one host-path literal is the same public-URL test vector in the privacy checker tests.
The public worktree command was:

```sh
uv run python tools/check_public_tree.py --root . --private-denylist "$PRIVATE_DENYLIST"
```

```text
PASS own Git root
PASS public data matches=0
```

## Marketplace release status

Date: 2026-10-24 (UTC).

The first test command from `$WORKSPACE/assist-live` was:

```sh
uv run pytest tests/test_marketplace.py -q
```

```text
E       ModuleNotFoundError: No module named 'tools.check_marketplace'
tests/test_marketplace.py:7: ModuleNotFoundError
1 failed in 0.22s
```

The explicit network command was:

```sh
uv run python tools/check_marketplace.py --minimum 2026.11 --live --record-status
```

```text
STATUS Q3 pending_release (recorded observation, not acceptance)
PASS Q3 status recorded
```

The [dated Marketplace record](research/q3-marketplace.md) gives the official sources and the pinned development source.
PyPI and GitHub reported `2026.10.4` as the latest stable release.
No stable `2026.11.x` release was in those responses.
The November release-note URL gave HTTP 404.

The rule document says that the Marketplace refuses repositories with HA OS apps.
The development source has an app-refusal branch only when the repository has no integration directory.
The released check must test app-only and mixed fixtures to resolve this difference.
The three-repository layout stays unchanged.
No Marketplace install trial ran. HACS validation is not Marketplace acceptance.

The offline status command was:

```sh
uv run pytest tests/test_marketplace.py -q && uv run python tools/check_marketplace.py --minimum 2026.11 --report docs/research/q3-marketplace.md --record-status
```

```text
25 passed in 0.34s
STATUS Q3 pending_release (recorded observation, not acceptance)
PASS Q3 status recorded
```

The acceptance command was:

```sh
uv run python tools/check_marketplace.py --minimum 2026.11 --report docs/research/q3-marketplace.md --require-accepted
```

```text
FAIL Q3 pending_release: HA 2026.11 has no recorded stable release
```

This command gave exit 1, as necessary before a release and actual install results.

The repository command was:

```sh
PRIVATE_DENYLIST="$PRIVATE_DENYLIST" task check
```

```text
32 files already formatted
All checks passed!
Success: no issues found in 9 source files
205 passed in 6.12s
PASS integration bootstrap
PASS CI
PASS own Git root
PASS history secrets commits=8
PASS public data matches=0
```

The Python `3.14.2` matrix commands used the same explicit audio dependencies as the pipeline checks above:

```sh
uv run --no-project --python 3.14.2 --with homeassistant==2026.10.1 --with pytest-homeassistant-custom-component==0.13.372 --with PyYAML==6.0.3 --with gazetteer-matcher==1.1.0 --with ha-ffmpeg==3.2.2 --with hassil==3.12.1 --with home-assistant-intents==2026.10.6 --with mutagen==1.48.1 --with pymicro-vad==1.0.1 --with pyspeex-noise==1.0.2 pytest tests/ -q
uv run --no-project --python 3.14.2 --with homeassistant==2026.10.3 --with pytest-homeassistant-custom-component==0.13.374 --with PyYAML==6.0.3 --with gazetteer-matcher==1.1.0 --with ha-ffmpeg==3.2.2 --with hassil==3.12.1 --with home-assistant-intents==2026.10.6 --with mutagen==1.48.1 --with pymicro-vad==1.0.1 --with pyspeex-noise==1.0.2 pytest tests/ -q
```

```text
205 passed in 6.17s
205 passed in 6.11s
```

No new external executable is necessary for these tests or the probe.
The network mode uses the Python standard library and must have the explicit `--live` flag.
The repository-local `pyright tools/check_marketplace.py tests/test_marketplace.py` command gave:

```text
0 errors, 0 warnings, 0 informations
```

The editor diagnostic snapshot reported 15 unresolved-import errors for the new test module.
The repository-local Pyright command, mypy command, and unit tests resolved the module with no errors.
Markdown has no language-server diagnostic source.
The ASD-STE100 checker and privacy checker examine those documents.

The ASD-STE100 checker gave 0 findings for each changed Markdown file.
The publication-file self-scan gave:

```text
self-scan denylist=0 host_paths=1 rfc1918=0
```

The one host-path literal is an unchanged public-URL test vector in the privacy checker tests.
The worktree check command was:

```sh
uv run python tools/check_public_tree.py --root . --private-denylist "$PRIVATE_DENYLIST"
```

```text
PASS own Git root
PASS public data matches=0
```

## Marketplace acceptance record invariants

Date: 2026-10-24 (UTC).
The status stays `pending_release`. The three-repository layout stays unchanged.

The offline status gate must find the complete check-again section, its five steps, release condition, validator path, and acceptance command.
A released record must have a stable validator tag equal to `release_version` and a source URL with that tag.
For each official release source, `latest_stable` must be equal to or newer than `release_version`.
The checker compares versions as numeric tuples.

The rule quotation includes the full official paragraphs about the HACS custom integration and HA OS apps.
The live probe can use `GITHUB_TOKEN` or `GH_TOKEN` for HTTPS GitHub API requests.
The token does not go to other sources or into output.
An API rate limit gives the named `github_rate_limit` failure with token instructions.
Fake-opener tests check this behavior without network access.

The test and status command from `$WORKSPACE/assist-live` was:

```sh
uv run pytest tests/test_marketplace.py -q && uv run python tools/check_marketplace.py --minimum 2026.11 --report docs/research/q3-marketplace.md --record-status
```

```text
42 passed in 0.35s
STATUS Q3 pending_release (recorded observation, not acceptance)
PASS Q3 status recorded
```

The tests include a synthetic released-and-installed record that gives `PASS Q3 accepted` through `main()`.
This synthetic record is not an actual Marketplace install result.
The actual dated record gives exit 1 with this command:

```sh
uv run python tools/check_marketplace.py --minimum 2026.11 --report docs/research/q3-marketplace.md --require-accepted
```

```text
FAIL Q3 pending_release: HA 2026.11 has no recorded stable release
```

The mutation tests remove the full procedure or its first four steps and corrupt release-source or validator-tag data.
Each corrupted record must give exit 1:

```sh
uv run pytest tests/test_marketplace.py -q -k 'pending_report_requires or stale_latest_stable or nonrelease_validator_tag or dev_commit_url'
```

```text
11 passed, 31 deselected in 0.22s
```

The repository gate was:

```sh
PRIVATE_DENYLIST="$PRIVATE_DENYLIST" task check
```

```text
32 files already formatted
All checks passed!
Success: no issues found in 9 source files
222 passed in 6.02s
PASS integration bootstrap
PASS CI
PASS own Git root
PASS history secrets commits=8
PASS public data matches=0
```

The Python `3.14.2` matrix commands above ran again with the same pinned dependencies.
The results for HA `2026.10.1` and HA `2026.10.3`, in that order, were:

```text
222 passed in 6.00s
222 passed in 5.99s
```

The network-isolated command was:

```sh
unshare -rn sh -c 'uv run pytest tests/test_marketplace.py -q && uv run python tools/check_marketplace.py --minimum 2026.11 --report docs/research/q3-marketplace.md --record-status'
```

```text
42 passed in 0.34s
STATUS Q3 pending_release (recorded observation, not acceptance)
PASS Q3 status recorded
```

The repository-root command `pyright tools/check_marketplace.py tests/test_marketplace.py` gave:

```text
0 errors, 0 warnings, 0 informations
```

The editor snapshot cannot resolve this module from the nested workspace root.
It reported 24 unresolved-import errors in the test module, with no checker-file errors or warnings.
Markdown has no language-server diagnostic source.
No import or configuration changes hide this difference.

## CI checks without and with a private denylist

Date: 2026-10-25 (UTC).
The public-tree check runs when no private denylist is set. It prints `NOT CHECKED private denylist`.
The check reads an external private denylist when `PRIVATE_DENYLIST` is set.

```sh
env -u PRIVATE_DENYLIST task check
PRIVATE_DENYLIST="$PRIVATE_DENYLIST" task check
```

Each command gave `227 passed`, `PASS integration bootstrap`, `PASS CI`, `PASS own Git root`, and `PASS public data matches=0`.
The first command printed `NOT CHECKED private denylist`.
The second command printed `PASS history secrets commits=10` and did not print the unchecked status.

The HA matrix commands used the workflow requirements for HA `2026.10.1` and `2026.10.3`.
Each command gave `227 passed`.
The CI workflow check and `actionlint` gave `PASS`.

## CI parity repair checks

Date: 2026-10-25 (UTC).
The two task commands ran after the CI parity test changes:

```sh
env -u PRIVATE_DENYLIST task check
PRIVATE_DENYLIST="$PRIVATE_DENYLIST" task check
```

Each command gave `32 files already formatted`, `All checks passed!`, `Success: no issues found in 9 source files`, `227 passed`, `PASS integration bootstrap`, `PASS CI`, `PASS own Git root`, and `PASS public data matches=0`.
The first command printed one `NOT CHECKED private denylist` line.
The second command printed `PASS history secrets commits=11` and no unchecked status.

The HA matrix commands ran again with the CI requirements:

```sh
export HA_VERSION=2026.10.1 PLUGIN_VERSION=0.13.372
uv run --no-project --python 3.14.2 --with "homeassistant==$HA_VERSION" --with "pytest-homeassistant-custom-component==$PLUGIN_VERSION" --with PyYAML==6.0.3 --with "gazetteer-matcher==1.1.0" --with "ha-ffmpeg==3.2.2" --with "hassil==3.12.1" --with "home-assistant-intents==2026.10.6" --with "mutagen==1.48.1" --with "pymicro-vad==1.0.1" --with "pyspeex-noise==1.0.2" pytest tests/ -q
export HA_VERSION=2026.10.3 PLUGIN_VERSION=0.13.374
uv run --no-project --python 3.14.2 --with "homeassistant==$HA_VERSION" --with "pytest-homeassistant-custom-component==$PLUGIN_VERSION" --with PyYAML==6.0.3 --with "gazetteer-matcher==1.1.0" --with "ha-ffmpeg==3.2.2" --with "hassil==3.12.1" --with "home-assistant-intents==2026.10.6" --with "mutagen==1.48.1" --with "pymicro-vad==1.0.1" --with "pyspeex-noise==1.0.2" pytest tests/ -q
```

Result: `227 passed in 7.22s` for HA `2026.10.1` and `227 passed in 7.42s` for HA `2026.10.3`.
`actionlint` and the CI workflow checker gave `PASS`.

## CI and private-denylist contract tests

Date: 2026-10-25 (UTC).
The baseline source with the test changes gave this result:

```sh
uv run --project "$WORKSPACE/assist-live" --locked pytest tests/test_ci.py tests/test_public_tree.py -q
```

Result: `1 failed, 83 passed in 2.86s`.
Only `test_checker_without_private_denylist_reports_unchecked` exited with code 2. The baseline checker gave an error because no `--private-denylist` value was set.
At baseline, the CI-to-Taskfile parity test gave `PASS`. It did not give a failure before this change.

Each CI mutation ran in a scratch copy. Table rows show test output for each command change, then for the unchanged CI command:

```text
BASELINE: 1 passed
M7: uv run --locked ruff format --check . -> uvx ruff format --check .: FAIL
M7 source reset: 1 passed
M8: uv run --locked mypy -> uvx mypy: FAIL
M8 source reset: 1 passed
M11: hassil==3.12.1 -> hassil==3.12.2: FAIL
M11 source reset: 1 passed
M3: pytest tests/ -q -> pytest tests -q: FAIL
M3 source reset: 1 passed
M13: add --no-sync to the CI HA command: FAIL
M13 source reset: 1 passed
```

After the change, `uv run --locked pytest tests/test_ci.py tests/test_public_tree.py -q` gave `84 passed`.

## Timer replay import

Date: 2026-10-25.

The [corpus contract](testing/corpus.md) records the source URL, archive SHA-256, license text location, selection rule, and automatic boundary methods.
The source is Timers and Such v1.0, Zenodo record `4662102`, with human voice only.
The internal `LICENSE` starts with `CC0 1.0 Universal`.
The archive SHA-256 is `c92772c830109a6d685b2106fa3f28fc7b1184bc74722045282ed7efb0cf135a`.

The import kept 200 held-out replay rows and 50 tuning replay rows.
The held-out partition has 30 nominal sessions. The tuning partition has 33 other nominal sessions.
Recording IDs and complete audio hashes do not overlap.
All 250 WAV headers report mono 16 kHz, 16-bit PCM.
The source CSV supplies the transcript and the timer slots for `HassStartTimer`.

The source session IDs do not prove individual speaker identity.
The source test selection used age, gender, and fluency combinations, with truthful reports as an assumption.
No corpus freeze or manual boundary approval is in this record.

The difference between the energy method and local Whisper word timestamps is more than 50 ms for 181 recordings.
The external review sheet contains those recordings and a random sample of 20 recordings.
The two groups overlap in 12 recordings.
It contains 189 PNGs and an index. Manual review is pending.
The pause and prefix sets stay empty until volunteer collection.

### Test-first and unit checks

The command `uv run pytest tests/test_corpus.py -q` gave this result before the archive-source implementation:

```text
TypeError: fetch() got an unexpected keyword argument 'cache'
13 failed, 93 passed in 4.50s
```

More tests showed that cache-directory and cache-file symlinks could go into Git repositories.
The last corpus test command gave:

```text
113 passed in 8.33s
```

Thirteen temporary code mutations each caused a test failure.
These checks include archive and member hashes, source paths, cache paths, HTTPS redirects, WAV format, and intent names.
The synthetic ZIP fixtures use no network or external command.
No CI dependency changed.

### Imported audio checks

The audio and archive cache stay external to Git.
The commands use `CORPUS_AUDIO` and `CORPUS_CACHE` for those locations:

```sh
uv run python tools/corpus.py fetch --labels tests/data/labels.jsonl --audio-root "$CORPUS_AUDIO"
uv run python tools/corpus.py check --labels tests/data/labels.jsonl --audio-root "$CORPUS_AUDIO" --synthetic tests/data/synthetic.jsonl --licenses tests/data/LICENSES.json --consent tests/data/consent-index.json
```

```text
PASS fetched locators (hashes checked)
PASS held_out replay count 200 speakers 30
PASS tuning replay count 50 speakers 33
FAIL held_out pause count 0 < 300
FAIL held_out pause speakers 0 < 10
FAIL held_out prefix count 0 < 30
FAIL tuning pause count 0 < 100
FAIL tuning prefix count 0 < 30
```

The check exits with status 1 because of those five collection failures.
One more check with `--freeze` gave the same failures and wrote no output.
The committed `corpus.sha256` stayed unchanged. It does not pin the imported rows.

One more check independently compared all selected archive bytes, CSV transcripts, slot values, and WAV headers with the imported rows.
It recalculated each RMS endpoint with scalar arithmetic and checked each ASR endpoint and review flag.
It checked the PNG signatures and the index coverage.
The archive-member fetch also gave `PASS` with network access disabled and a new external audio root.

### Repository and HA checks

The command `PRIVATE_DENYLIST="$PRIVATE_DENYLIST" task check` gave:

```text
32 files already formatted
All checks passed!
Success: no issues found in 9 source files
242 passed in 9.53s
PASS integration bootstrap
PASS CI
PASS own Git root
PASS history secrets commits=10
PASS public data matches=0
```

The two Python 3.14.2 HA runs used the pinned optional-component packages from the CI contract:

```sh
uv run --no-project --python 3.14.2 --with homeassistant==2026.10.1 --with pytest-homeassistant-custom-component==0.13.372 --with PyYAML==6.0.3 --with gazetteer-matcher==1.1.0 --with ha-ffmpeg==3.2.2 --with hassil==3.12.1 --with home-assistant-intents==2026.10.6 --with mutagen==1.48.1 --with pymicro-vad==1.0.1 --with pyspeex-noise==1.0.2 pytest tests/ -q
uv run --no-project --python 3.14.2 --with homeassistant==2026.10.3 --with pytest-homeassistant-custom-component==0.13.374 --with PyYAML==6.0.3 --with gazetteer-matcher==1.1.0 --with ha-ffmpeg==3.2.2 --with hassil==3.12.1 --with home-assistant-intents==2026.10.6 --with mutagen==1.48.1 --with pymicro-vad==1.0.1 --with pyspeex-noise==1.0.2 pytest tests/ -q
```

```text
HA 2026.10.1: 242 passed in 8.95s
HA 2026.10.3: 242 passed in 8.30s
```

The self-scan counts were `denylist=0 private_ip=0 audio_files=0 absolute_home=1`.
The literal home-path result is a public URL test vector, not a local filesystem path.
The authoritative history and public-data checks gave the three PASS lines above.
The ASD-STE100 checker gave 0 findings for the corpus instructions.

## CTC boundary checks

Date: 2026-10-25.

The automatic boundary cross-check uses known-transcript `MMS_FA` CTC output from `torchaudio==2.7.1+cpu` and `torch==2.7.1+cpu`.
The aligner ran on CPU in an external Python `3.12.13` environment.
The [corpus instructions](testing/corpus.md#automatic-voice-boundaries) give the commands, model SHA-256, parameters, and sample conversion.
No aligner dependency or model weights are in the repository.

All 250 known transcripts gave CTC results.
The energy-minus-aligned median is `-77.53125 ms`, with p10 `-217.90625 ms`, p90 `69.15 ms`, and maximum `2128.375 ms`.
The maximum absolute difference is also `2128.375 ms`.
The paired median of CTC-end minus Whisper-end is `-1.78125 ms`.

The 50 tuning recordings have a median energy-minus-aligned difference of `3.3125 ms`.
This is below the `10 ms` systematic-bias threshold, so the energy parameters stay unchanged.
The held-out median is `-87.0625 ms`. No held-out statistic selected the energy parameters.
The English wav2vec2 CTC alternative gave 46 tuning flags, compared with 39 for `MMS_FA`.

The current rule flags 190 recordings. The prior Whisper rule flagged 181 recordings.
The causes overlap: 178 boundary differences, 64 low-confidence recordings, and 59 possible transcript differences.
The external review sheet has 195 PNGs with aligned word boundaries, word scores, and the two endpoint markers.
The same 20 random recordings stay in the sheet, with 15 also in the flagged group.

This result does not decrease manual review work.
A decision about the endpoint method stays necessary before acceptance.
The corpus is not frozen.

The command `uv run pytest tests/test_corpus.py -q -k 'ctc_boundary_flag or imported_ctc_flags'` first gave:

```text
ImportError: cannot import name 'boundary_review_reasons' from 'tools.corpus'
13 failed, 113 deselected in 0.54s
```

The full command `uv run pytest tests/test_corpus.py -q` gave:

```text
126 passed in 5.08s
```

All 19 code mutations caused a test failure.
Six mutations test the CTC difference limit, the two confidence limits, transcript mismatch, CTC failure, and flag consistency.
A check independently recalculated all RMS endpoints and compared all CTC words, sample limits, scores, and flags with the external model output.
It also checked all source bytes, transcripts, timer slots, PNG signatures, and review coverage.

The corpus command from the instructions gave:

```text
PASS held_out replay count 200 speakers 30
PASS tuning replay count 50 speakers 33
FAIL held_out pause count 0 < 300
FAIL held_out pause speakers 0 < 10
FAIL held_out prefix count 0 < 30
FAIL tuning pause count 0 < 100
FAIL tuning prefix count 0 < 30
```

The command with `--freeze` refused to write a manifest. The committed digest stayed unchanged.

The command `PRIVATE_DENYLIST="$PRIVATE_DENYLIST" task check` gave:

```text
32 files already formatted
All checks passed!
Success: no issues found in 9 source files
255 passed in 9.46s
PASS integration bootstrap
PASS CI
PASS own Git root
PASS history secrets commits=10
PASS public data matches=0
```

The two Python 3.14.2 HA matrix commands from the earlier record gave:

```text
HA 2026.10.1: 255 passed in 9.12s
HA 2026.10.3: 255 passed in 8.97s
```

## Local corpus boundaries and source checks

Date: 2026-10-25.

The local boundary tool builds one self-contained HTML file, imports manual samples, and compares automatic markers with manual samples.
The recording kit supplies consent text and 40 pause prompts for 400 recordings across two partitions.
No manual voice decision, volunteer recording, parameter change, or corpus freeze is complete.
The 30-minute estimate for 50 tuning rows is a planning estimate, not a measured result.

The first test command was:

```sh
uv run --locked pytest tests/test_corpus.py tests/test_annotate_corpus.py -q
```

The initial code did not have the declaration, source-record, download-limit, or manual-boundary guards:

```text
FAILED tests/test_corpus.py::test_missing_fields_are_rejected[last_voice_annotation]
AssertionError: assert []
32 failed, 127 passed in 5.97s
```

The archive provenance tests also ran before their implementation:

```sh
uv run --locked pytest tests/test_corpus.py -q -k archive_provenance
```

```text
14 failed, 145 deselected in 0.53s
```

The same corpus test command after implementation gave:

```text
179 passed in 8.85s
```

Nineteen numbered mutation tests stopped at their intended assertions.
These tests remove the declaration, automatic method, archive provenance, source-record, license-byte, download-limit, and manual-flag guards.
They also remove import checks for the annotator, duplicates, sample types and limits, hashes, lengths, fields, partition, notes, and version.
One test checks the skip no-op.
The held-out parameter-writer mutation is not applicable because `compare` has no parameter writer.
Unknown IDs also cause failure at the necessary record lookup, independently of the explicit guard.

The browser check used a synthetic tone, not human audio.
Headless Chromium checked waveform clicks, 10 ms and 1 ms keys, the 500 ms loop, JSON export, and storage after reload.
The browser check is external to CI and does not add a test dependency.
The 50-row tuning page built with:

```sh
uv run --locked python tools/annotate_corpus.py build --labels tests/data/labels.jsonl --audio-root "$CORPUS_AUDIO" --split tuning --output "$ANNOTATION_DIR"
```

```text
PASS annotation page rows=50
```

The output path stays external to the repository because the HTML file includes audio.
The cached fetch used the license digest and the archive pin:

```sh
uv run --locked python tools/corpus.py fetch --labels tests/data/labels.jsonl --audio-root "$CORPUS_AUDIO" --cache "$CORPUS_CACHE"
uv run --locked python tools/corpus.py check --labels tests/data/labels.jsonl --audio-root "$CORPUS_AUDIO" --synthetic tests/data/synthetic.jsonl --licenses tests/data/LICENSES.json --consent tests/data/consent-index.json
```

```text
PASS fetched locators (hashes checked)
PASS held_out replay count 200 speakers 30
PASS tuning replay count 50 speakers 33
FAIL held_out pause count 0 < 300
FAIL held_out pause speakers 0 < 10
FAIL held_out prefix count 0 < 30
FAIL tuning pause count 0 < 100
FAIL tuning prefix count 0 < 30
```

The corpus check exits 1 for those five collection shortages. It does not write a freeze.

The repository command was `PRIVATE_DENYLIST="$PRIVATE_DENYLIST" task check`:

```text
35 files already formatted
All checks passed!
Success: no issues found in 10 source files
313 passed in 12.74s
PASS integration bootstrap
PASS CI
PASS own Git root
PASS history secrets commits=15
PASS public data matches=0
```

The floor-Python HA commands agree with the shipped CI dependencies:

```sh
uv run --no-project --python 3.14.2 --with homeassistant==2026.10.1 --with pytest-homeassistant-custom-component==0.13.372 --with PyYAML==6.0.3 --with gazetteer-matcher==1.1.0 --with ha-ffmpeg==3.2.2 --with hassil==3.12.1 --with home-assistant-intents==2026.10.6 --with mutagen==1.48.1 --with pymicro-vad==1.0.1 --with pyspeex-noise==1.0.2 pytest tests/ -q
uv run --no-project --python 3.14.2 --with homeassistant==2026.10.3 --with pytest-homeassistant-custom-component==0.13.374 --with PyYAML==6.0.3 --with gazetteer-matcher==1.1.0 --with ha-ffmpeg==3.2.2 --with hassil==3.12.1 --with home-assistant-intents==2026.10.6 --with mutagen==1.48.1 --with pymicro-vad==1.0.1 --with pyspeex-noise==1.0.2 pytest tests/ -q
```

```text
HA 2026.10.1: 313 passed in 13.48s
HA 2026.10.3: 313 passed in 12.18s
```

The ASD-STE100 checker gave 0 findings for the changed Markdown files.
The public-tree check gave `PASS public data matches=0`.
The fixed-string self-scan found no denylist terms, private IPv4 addresses, or audio files.
Its one literal home-path result is the unchanged public URL test vector.
No new external test tool or project dependency is necessary.

## Pause interval fields

Date: 2026-10-25.

The corpus schema checks `pause_intervals_ms`, `executable_prefix_intervals_ms`, and the necessary `speaker_type` field.
The page marks pauses and executable-prefix boundaries without a change to the last voice sample.
Import writes the manual interval lists and the first pause sample boundaries.
The `compare` command accepts tuning rows only.

The initial test command was:

```sh
uv run --locked pytest tests/test_corpus.py tests/test_annotate_corpus.py -q
```

Its result was `35 failed, 188 passed`.
The missing-field tests reported `AssertionError: assert []` for the three necessary fields.
The held-out `compare` test also gave an unsatisfactory result before the restriction: `AssertionError: assert 0 != 0`.

The complete repository check command was:

```sh
PRIVATE_DENYLIST="$PRIVATE_DENYLIST" task check
```

```text
35 files already formatted
All checks passed!
Success: no issues found in 10 source files
365 passed in 11.89s
PASS integration bootstrap
PASS CI
PASS own Git root
PASS history secrets commits=17
PASS public data matches=0
```

The two floor-Python commands were:

```sh
uv run --no-project --python 3.14.2 --with homeassistant==2026.10.1 --with pytest-homeassistant-custom-component==0.13.372 --with PyYAML==6.0.3 --with gazetteer-matcher==1.1.0 --with ha-ffmpeg==3.2.2 --with hassil==3.12.1 --with home-assistant-intents==2026.10.6 --with mutagen==1.48.1 --with pymicro-vad==1.0.1 --with pyspeex-noise==1.0.2 pytest tests/ -q
uv run --no-project --python 3.14.2 --with homeassistant==2026.10.3 --with pytest-homeassistant-custom-component==0.13.374 --with PyYAML==6.0.3 --with gazetteer-matcher==1.1.0 --with ha-ffmpeg==3.2.2 --with hassil==3.12.1 --with home-assistant-intents==2026.10.6 --with mutagen==1.48.1 --with pymicro-vad==1.0.1 --with pyspeex-noise==1.0.2 pytest tests/ -q
```

```text
HA 2026.10.1: 365 passed in 11.71s
HA 2026.10.3: 365 passed in 12.09s
```

The corpus command used the pinned archive cache and an external audio directory:

```sh
uv run --locked python tools/corpus.py fetch --labels tests/data/labels.jsonl --audio-root "$CORPUS_AUDIO" --cache "$CORPUS_CACHE"
uv run --locked python tools/corpus.py check --labels tests/data/labels.jsonl --audio-root "$CORPUS_AUDIO" --synthetic tests/data/synthetic.jsonl --licenses tests/data/LICENSES.json --consent tests/data/consent-index.json
```

```text
PASS fetched locators (hashes checked)
PASS held_out replay count 200 speakers 30
PASS tuning replay count 50 speakers 33
FAIL held_out pause count 0 < 300
FAIL held_out pause speakers 0 < 10
FAIL held_out prefix count 0 < 30
FAIL tuning pause count 0 < 100
FAIL tuning prefix count 0 < 30
```

The five collection shortages stay unchanged. No corpus freeze is complete.
All 250 replay rows declared `speaker_type=human` before this schema change.
The complete `labels.jsonl` file is byte-identical, with SHA-256 `9612197a4e95598935844d8236d1732da0001388db78e2d14d40bea0c2283f6c`.

Temporary synthetic WAV files supplied a pause row and a prefix row through the page and importer.
The imported rows satisfy the server policy rules in the test fixture, with no cross-repository dependency.
The fixture cites `assist-live-server/tools/tune_profiles.py` at commit `6f8b3b07195040d0a8d43ee4123e5f8f83b96283`.
A script checked the page controls and JSON export. No browser trial is complete.
No new external program or dependency is necessary for the repository tests.

Seventeen numbered mutations parsed correctly and gave unsatisfactory results in their target tests.
They include necessary fields, interval lists and pairs, numeric boundaries, time limits, order, overlap, import checks, manual declarations, and tuning-only `compare`.
The production files stayed unchanged during these mutation tests.

The ASD-STE100 check gave 0 findings for the changed Markdown files.
The privacy self-scan found 0 private terms, 0 private IPv4 addresses, and 0 audio files.
Its one literal home-path result is the unchanged public URL test vector.
The public-tree check gave `PASS public data matches=0`.

## Per-satellite voice forwarding

Date: 2026-10-25 (UTC).

The offline HA tests use two anonymous satellite keys.
They check turn separation, announcements, follow-ups, restart markers, fallback metadata, and the selected pipeline voice.
Two input-cancellation tests check that a stopped server sender does not remove future audio or text.
The runtime test adds the entity pair to the selected device and saves a stable pipeline ID.

The first forwarding test run gave this result before the runtime modules were available:

```text
ModuleNotFoundError: No module named 'custom_components.assist_live.ledger'
1 failed, 14 errors
```

Commands from the repository root:

```sh
uv run --locked pytest tests/test_config_flow.py tests/test_stt_forward.py tests/test_tts_forward.py tests/test_ledger.py tests/test_repairs.py tests/test_tts_lookup_contract.py -q
PRIVATE_DENYLIST="$PRIVATE_DENYLIST" task check
task package-check
task hassfest
actionlint
```

Results:

```text
26 passed in 0.45s
48 files already formatted
All checks passed!
Success: no issues found in 15 source files
419 passed in 11.03s
PASS integration bootstrap
PASS CI
PASS own Git root
PASS history secrets commits=19
PASS public data matches=0
PASS packaging (local check, not Marketplace or HACS-default acceptance)
Integrations: 1
Invalid integrations: 0
```

`actionlint` gave exit code 0 with no output.
Hassfest accepts the unreleased client pin. This is not a client release or an installation claim.

### HA version matrix

Each command uses Python 3.14.2.
The first matrix commands used client source `051bc1bb1dabf0fdaa76fee0736b97128b265ab3`.

```sh
task ha-minimum
uv run --no-project --python 3.14.2 --with homeassistant==2026.10.3 --with pytest-homeassistant-custom-component==0.13.374 --with PyYAML==6.0.3 --with gazetteer-matcher==1.1.0 --with ha-ffmpeg==3.2.2 --with hassil==3.12.1 --with home-assistant-intents==2026.10.6 --with mutagen==1.48.1 --with pymicro-vad==1.0.1 --with pyspeex-noise==1.0.2 --with 'assist-live-client @ git+https://github.com/legion-works/assist-live-server@051bc1bb1dabf0fdaa76fee0736b97128b265ab3#subdirectory=client' pytest tests/ -q
```

The HA 2026.10.3 command gave `419 passed in 10.94s`.
The TTS lookup signature test runs in that suite.

The minimum command cannot resolve its dependencies:

```text
error: No solution found when resolving `--with` dependencies
cause: Because homeassistant==2026.10.1 depends on aiohttp==3.14.4 and assist-live-client==0.0.0 depends on aiohttp==3.14.5, we can conclude that assist-live-client==0.0.0 and homeassistant==2026.10.1 are incompatible.
And because only assist-live-client==0.0.0 is available, we can conclude that all versions of assist-live-client and homeassistant==2026.10.1 are incompatible.
And because you require homeassistant==2026.10.1 and assist-live-client, we can conclude that your requirements are unsatisfiable.
```

The minimum-version suite did not run with that client source.
The checks did not override the dependency conflict.

Client source `8622bf1ac781227e900e98d0a04a6ff9023ad625` declares `aiohttp>=3.14.4,<4`.
The four Git source pins and the lock use that commit.
The manifest keeps `assist-live-client==0.0.0`.
The same matrix commands, with that new client source, gave these results:

```text
HA 2026.10.1: 421 passed in 11.42s
HA 2026.10.3: 421 passed in 12.01s
```

Each suite includes the TTS lookup signature contract.

### Workflow and corpus guards

The mandatory CI `secrets` task runs the public-tree history check for this repository.
Its Gitleaks installation uses the same checked 8.30.0 archive as the test tasks.
The two test tasks install Node 22.22.0 for the page callback test.
The CI checker compares each installation to one version and checksum template.
The page test gives a named assertion if Node is missing or its version does not start with 22.

The corpus checker names a missing interval field as `missing`.
The page does not accept a prefix boundary without a finite pause end.
The copied server policy test states its sync rule.

Twenty-one isolated mutations gave test failures, with no collection errors.
They include closure on `idle`, cross-satellite closure, a consumed TTS generator, voice removal, and external VAD.
They also include removal of the public-tree step, weak manifest pins, obsolete flow strings, and installation checksum changes.
The production files did not change during these probes.

The privacy self-scan gave 0 private terms, 0 private IPv4 addresses, and 0 audio files.
Its one literal home-path result is the unchanged public URL test vector.
The public-tree checker gave `PASS public data matches=0`.

Device trials have not run. No test hardware is available at this time.
Sentence-boundary continuation is not available through the current client API.

### Last local checks

The full forwarding command, `task check`, and `task package-check` gave these results with the compatible client source:

```text
28 passed in 0.52s
48 files already formatted
All checks passed!
Success: no issues found in 15 source files
421 passed in 12.15s
PASS integration bootstrap
PASS CI
PASS own Git root
PASS history secrets commits=19
PASS public data matches=0
PASS packaging (local check, not Marketplace or HACS-default acceptance)
```

Hassfest gave `Invalid integrations: 0`.
`actionlint` gave exit code 0 with no output.

## Virtual conversation and operation records

Date: 2026-10-25.

The initial harness test used this command:

```sh
uv run --locked pytest tests/test_test_environment.py -q
```

It gave this failure before the tool was available:

```text
E ModuleNotFoundError: No module named 'tools.test_environment'
1 failed
```

The harness gave `14 passed in 0.52s` with the same command.
The tests use the stock HA conversation path for timers, service calls, exposure rules, areas, and commands with time intervals.
They check the actual long-response delta stream and make sure that short responses give no deltas.

With `ASSIST_LIVE_TEST_TOKEN_FILE` set to an external test credential file, this command ran on the isolated HA test container:

```sh
uv run python tools/test_environment.py --labels tests/data/labels.jsonl --split held_out --install-virtual --check-evidence
```

```text
PASS virtual intent coverage
PASS short and long groups
PASS transcript intent action evidence
```

The run used 200 held-out commands, with 100 commands in each reply group and 400 records across the two phase runs.
These are text-path checks, not audio replay or latency measurements.
The public config-entry API also gave satisfactory single-entry, removal, and installation checks.
See [Virtual intent tests](testing/virtual-intents.md) for the record contract and limits.

## Stored state and contributor checks

Date: 2026-10-25.

Stored turn data has payload version 1.
The reader accepts the prior dictionary and list shapes.
Tests show that invalid keys, row fields, cursor types, and timing values do not stop setup.
Correct rows and cursors stay available.
A generic log line and an HA repair report invalid stored entries without their content.

The private-denylist tests check unset, correct, missing-file, and denied inputs through the Taskfile command.
An unset `PRIVATE_DENYLIST` prints `NOT CHECKED private denylist` and keeps all other checks.
A set `PRIVATE_DENYLIST` keeps failure behavior for unavailable input and denied content.
This repository command checks the record, response-group, stream, stored-state, fixture-source, and private-denylist guards:

```sh
uv run --locked pytest tests/test_test_environment.py tests/test_config_flow.py tests/test_ci.py -q
```

## Client source and HA checks

Date: 2026-10-25.

The development client source is `961cacb31a013fceee612b245ea9c3cb5d745106`.
The lockfile, Taskfile, and CI use this source.
The release manifest requirement stays at `assist-live-client==0.0.0`.

```sh
PRIVATE_DENYLIST="$PRIVATE_DENYLIST" task check
env -u PRIVATE_DENYLIST task check
task ha-minimum
task package-check
task hassfest
```

The current and minimum HA suites each gave `475 passed`.
The current suite uses HA 2026.10.3. The minimum suite uses HA 2026.10.1 and Python 3.14.2.
The current code checks gave these lines:

```text
54 files already formatted
All checks passed!
Success: no issues found in 16 source files
PASS integration bootstrap
PASS CI
PASS own Git root
PASS history secrets commits=21
PASS public data matches=0
PASS packaging (local check, not Marketplace or HACS-default acceptance)
```

The check without the private denylist also printed `NOT CHECKED private denylist`.
Hassfest gave `Integrations: 1` and `Invalid integrations: 0`.

## Package files and virtual record boundaries

Date: 2026-10-25.

The package checker has an explicit source-file set.
In a Git worktree, it checks files in the Git index and untracked files that Git does not ignore.
Without Git metadata, it checks all files in the package folder.
No Python bytecode file is in the permitted set.
Tests check nested agent copies, unexpected files, ignored bytecode, bytecode in the Git index, and archive contents.

The stored-state tests also check a correct satellite name that is not in the config entry.
The fixture-source tests remove each necessary agent file independently.
Each missing file gives one named failure.

The replayed corpus text is not an STT result.
The intent and operation check does not compare the input transcript with itself.
The public inventory check uses entity states and identifiers on the selected timer device.

```sh
uv run --locked pytest tests/test_test_environment.py tests/test_config_flow.py tests/test_ci.py -q
uv run --locked pytest tests/test_test_environment.py -q
```

```text
95 passed in 5.80s
22 passed in 0.59s
```

The isolated-container command in [Virtual intent tests](testing/virtual-intents.md) gave the unchanged result lines:

```text
PASS virtual intent coverage
PASS short and long groups
PASS transcript intent action evidence
```

The full gates used these commands:

```sh
PRIVATE_DENYLIST="$PRIVATE_DENYLIST" task check
env -u PRIVATE_DENYLIST task check
task ha-minimum
task package-check
task hassfest
```

The private-denylist run gave `496 passed in 24.03s`.
The run without that input gave `496 passed in 20.44s` and `NOT CHECKED private denylist`.
The minimum HA run gave `496 passed in 21.65s`.
The other result lines were:

```text
54 files already formatted
All checks passed!
Success: no issues found in 16 source files
PASS integration bootstrap
PASS CI
PASS own Git root
PASS history secrets commits=22
PASS public data matches=0
PASS packaging (local check, not Marketplace or HACS-default acceptance)
Integrations: 1
Invalid integrations: 0
```

## Bounded STT fallback

Date: 2026-10-25 (UTC).

Each turn has one bounded audio buffer and one initial clock.
The checks include 199/201 ms for health, 599/601 ms for server messages, 15 s for audio, and 20 s for fallback.
They also include replay order, byte limits, local voice history, engine properties, circular selection, cancellation, and complete transcripts.
The time checks use a controlled event-loop clock.

The first test run used this command:

```sh
cd "$WORKSPACE/assist-live"
uv run pytest tests/test_stt_fallback.py -q --tb=short
```

The tests gave failure results for missing fallback behavior.
The first clock fixture could not use an active event loop.
After that fixture correction, the result for the selected tests was:

```text
ModuleNotFoundError: No module named 'custom_components.assist_live.stt_fallback'
AssertionError: assert False
3 failed, 1 passed, 16 deselected, 1 error in 0.45s
```

The assertion checks that the health path ends after 201 ms.
The completed implementation gave these results:

```sh
uv run pytest tests/test_stt_fallback.py tests/test_stt_forward.py tests/test_ledger.py -q
PRIVATE_DENYLIST="$PRIVATE_DENYLIST" task check
task ha-minimum
task hassfest
```

```text
55 passed in 2.04s
57 files already formatted
All checks passed!
Success: no issues found in 17 source files
527 passed in 23.57s
PASS integration bootstrap
PASS CI
PASS own Git root
PASS history secrets commits=23
PASS public data matches=0
527 passed in 24.09s
Integrations: 1
Invalid integrations: 0
```

Eight numbered changes each gave a test failure:

1. The fallback deadline starts again at failover.
2. The first live audio chunk occurs two times.
3. The kept audio does not contain one byte.
4. Local audio restarts the server-message timer.
5. Fallback starts after a complete server transcript.
6. An error result supplies command text that is not complete.
7. The audio buffer has no byte limit.
8. The fallback chain accepts an assist-live entity.

These checks ran changed modules in memory. They did not change source files.
The `stage` values `fallback_used`, `stt_final`, and `stt_failed` apply without a new value.
No device or household recording was part of these tests.
Device measurements stay open because no test device is available.

## Native TTS format

Date: 2026-10-25.

The client source pin is `ee404d406942fbeb64d6c2380366eb380a2ca403` in the project metadata, lockfile, Taskfile, and CI workflow.

The manifest has the requirement `assist-live-client==0.0.0`.

The TTS entity reads the declared PCM format before it writes audio. It calculates the WAV byte rate and the number of bytes for each sample frame from that format.

The entity counts sentence-end items in request-local state. The current ledger step names cannot store this count. Resume after the last complete sentence is not part of this change.

If server audio has a failure after the first audio item, the entity stops the stream and reports `assist_live_tts_failed`. It does not continue at the next sentence.

The first typed-stream test run, before the client pin changed, gave:

```text
6 failed, 8 passed
```

After the client pin changed and before the entity used `tts_stream()`, the TTS test run gave:

```text
6 failed, 8 passed
```

The TTS command after the implementation was:

```sh
uv run --locked pytest tests/test_tts_forward.py -q
```

```text
15 passed in 0.70s
```

The live probe used the pinned server source and the read-only Piper voice files.

The scratch source copy had the same 112 files as the pinned revision.

The integration TTS entity sent a short text to the server. The reply began with a 44-byte WAV header. Its sample rate was 22050 Hz. Its byte rate was 44100. Its sample frame size was 2 bytes.

The reply had 73216 audio bytes. At 44100 bytes for each second, this is 1.660 seconds of audio.

The header bytes agree with the values from `struct.pack`.

An inert `backend=object()` value was the probe sentinel.

The health route reports unhealthy when only `tts_provider` is set.

The TTS audio route accepts the provider. The probe sent TTS to Piper. The next server writer must repair the health route.

The live probe used the integration project configuration and a temporary test. The test used only local socket connections.

The five mutations changed one behavior at a time. Each test for this work identified the incorrect result:

| Mutation | Test result |
|---|---|
| Set the 22050 Hz rate to 16000 Hz | The 22050 Hz header test reported byte 24 as incorrect. |
| Set the byte rate to 32000 | The 22050 Hz header test reported byte 28 as incorrect. |
| Accepted audio before the format item | The audio-before-format test got an assertion error, not fallback. |
| Played an unsupported codec | The unsupported-format test received server audio, not fallback. |
| Dropped the selected voice | The pipeline-voice test found an empty voice. |

The count stays in local request state. This change does not add a sentence-end step to the ledger.

## Audio failure paths and client source checks

Date: 2026-10-26.

The TTS entity selects fallback when the server sends a format without an audio item.
The WAV header uses the validated format values for 16000 Hz or 22050 Hz PCM.
The entity accepts sentence-end items before and after audio without a sentence counter.
Continuation at a sentence boundary is not available in the integration.

Unexpected STT and TTS failures give one warning with the error type, not the error message.
Tests plant sensitive text in error messages and check that it does not show in the logs.
The 200 ms STT health limit starts at the health call, after the turn-store save.
The audio-input deadline test has its own time limit.

The CI checker reads the client source revision from `pyproject.toml`.
It compares that revision with the lockfile, Taskfile, and CI workflow.
Each mismatch gives an error that names the file.

Before the code changes, the command was:

```sh
uv run --locked pytest tests/test_tts_forward.py tests/test_stt_fallback.py tests/test_ci.py -q
```

```text
13 failed, 101 passed in 2.58s
```

The first run included CI tests for an unavailable root argument.
The tests use an isolated module path and the same checker interface.
Before the checker changes, the CI tests gave:

```sh
uv run --locked pytest tests/test_ci.py -k client_pin -q --tb=short
```

```text
Failed: DID NOT RAISE <class 'ValueError'>
ValueError: HA component requirements command
4 failed, 46 deselected in 0.49s
```

After the code changes, the same command gave:

```text
113 passed in 4.26s
```

Two more lockfile tests check the declared revision and resolved commit independently.
The full suite includes these tests:

```sh
PRIVATE_DENYLIST="$PRIVATE_DENYLIST" task check
task ha-minimum
task package-check
task hassfest
```

```text
57 files already formatted
All checks passed!
Success: no issues found in 17 source files
556 passed in 16.91s
PASS integration bootstrap
PASS CI
PASS own Git root
PASS history secrets commits=28
PASS public data matches=0
556 passed in 16.62s
PASS packaging (local check, not Marketplace or HACS-default acceptance)
Integrations: 1
Invalid integrations: 0
```

Twenty isolated mutations each caused a test failure.
These included missing warnings, error-message disclosure, an empty audio stream, unsupported rates, and incorrect WAV fields.
They also included sentence stops, a turn-relative health limit, and missing source-pin checks.
With a 60 s input limit, the deadline test gave `TimeoutError` in 1.544 s, with test startup.

The removed counter had no reader and no effect on output.
Its removal does not make a new behavior test necessary.
The sentence-end tests check the output before and after audio.
Human-readable instructions have no executable behavior test.
The setup instructions agree with the client format and sentence-end items.
The STT instructions state the 15 s limit from the start of the turn.

## Streamed TTS continuation

Date: 2026-10-26 (UTC).

The entity sends each text part without a full-reply wait and keeps a bounded copy for fallback.
The copy limit is 16,384 characters. The limit does not count UTF-8 bytes.
The health check has its own 200 ms limit and checks the selected audio function.
An older server without function flags selects fallback.

The first contract run used:

```sh
uv run pytest tests/test_tts_stream.py tests/test_tts_fallback.py -q
```

```text
14 failed, 12 passed in 1.19s
ModuleNotFoundError: No module named 'custom_components.assist_live.diagnostics'
```

The initial tests also found missing continuation, voice defaults, and notification settings.
A non-ASCII test found the byte-count error before the character-count change:

```sh
uv run pytest tests/test_tts_stream.py::test_two_byte_text_at_character_limit_is_accepted -q
```

```text
HomeAssistantError: TTS text limit is 16384 UTF-8 bytes
1 failed in 0.28s
```

The current contract checks use:

```sh
uv run pytest tests/test_tts_stream.py tests/test_tts_fallback.py tests/test_tts_lookup_contract.py -q
PRIVATE_DENYLIST="$PRIVATE_DENYLIST" task check
```

```text
46 passed in 0.64s
62 files already formatted
All checks passed!
Success: no issues found in 19 source files
599 passed in 17.30s
PASS integration bootstrap
PASS CI
PASS own Git root
PASS history secrets commits=29
PASS public data matches=0
```

Python 3.14.2 and HA 2026.10.3 supplied this local test run.
The private TTS lookup contract stays in the minimum-HA test matrix.
The client source pin is `8f3d60a4bb19122a760ff22ae83f7be68f1f95e6`.
The manifest requirement stays `assist-live-client==0.0.0`.

Continuation uses the last complete sentence and the same audio format.
The fallback WAV parser removes the header and checks the PCM format before output.
No complete sentence, an empty fallback, or a format difference stops the audio and reports the full reply through the failure event.
The optional notification uses the public `persistent_notification.create` service with `message` and `title`.
It does not run the conversation or the device operation again.
Diagnostics contain failure counts and fallback modes, without reply text or credentials.

Thirteen isolated mutations each caused a test failure.
The checks included full-text waits, an exhausted generator, duplicate parts, format differences, and a kept WAV header.
They also included an operation run again, a missing voice, an ignored function flag, and credentials in diagnostics.
The remaining checks included byte counts, notification settings, sentence markers, and type-only error logs.

## Complete TTS replies and transport errors

Date: 2026-10-26 (UTC).

A server error after the last complete sentence does not mean that reply text is missing.
The diagnostics counter `late_server_failures` counts this condition until integration setup starts again.
The integration keeps the type-only error log.
It does not mark `tts_failed`, fire `assist_live_tts_failed`, send a notification, or start fallback.
The WAV parser skips other RIFF chunks before `data` and uses only `fmt` and `data`.

The first test run used:

```sh
uv run pytest tests/test_tts_fallback.py::test_complete_reply_counts_only_late_server_errors -q
```

```text
KeyError: 'late_server_failures'
2 failed in 0.30s
```

The same command after the counter change gave:

```text
2 passed in 0.26s
```

The test checks the usual end and a server error after all sentence markers.
It checks two requests, correct audio, the diagnostics count, and no failure event or notification.
It also checks that logs contain only the error type.
An isolated mutation removed the counter increment.
The source stayed correct Python, and the tests gave `1 failed, 1 passed` with `assert 0 == 1`.

The TTS contract command used:

```sh
uv run pytest tests/test_tts_stream.py tests/test_tts_fallback.py tests/test_tts_lookup_contract.py -q
```

```text
48 passed in 0.64s
```

## Server text positions for TTS continuation

Date: 2026-10-26 (UTC).

The client source pin is `b4a920241e4131df34df678de1faab5e9cec59b0`.

The [server protocol](https://github.com/legion-works/assist-live-server/blob/b4a920241e4131df34df678de1faab5e9cec59b0/docs/protocol.md) states:

"The last position lets the fallback continue from `full_text[text_end:]` when the audio formats agree."

It also states: "Older peers reject unknown keys in the two directions."
The entity uses its current health result to request `text_positions` only when the server advertises that function.
It uses the last marker position and removes whitespace at the start of the remaining text.
It has no local punctuation or abbreviation rules.

The first test run used:

```sh
uv run pytest tests/test_tts_fallback.py -q -k 'server_position or missing_position or oversized_position'
```

```text
E       assert [False] == [True]
18 failed, 23 deselected in 0.69s
```

The tests use fake client streams for positions before and after the first audio.
They check abbreviations, attached quotation marks, emoji, an astral character, `0`, and two successive markers.
The fallback receives only the correct remaining text, one time, without a second WAV header.
The tests also check one health read and one read of each HA text part.

An older server, a missing position, and a last marker without a position use the full-text failure event.
A fake WebSocket supplies a position greater than the sent text length to the client decoder.
The decoder gives `ProtocolError`, and the entity sends the full-text failure event without fallback audio.

The implementation check used:

```sh
uv run pytest tests/test_tts_stream.py tests/test_tts_fallback.py tests/test_tts_forward.py -q
```

```text
88 passed in 1.08s
```

Eight temporary mutations each caused test failures:

| Mutation | Result |
| --- | --- |
| Disable the position request | `17 failed, 1 passed` |
| Request positions from an older server | `1 failed` |
| Add one to the position | `2 failed, 12 passed` |
| Subtract one from the position | `14 failed` |
| Keep a previous position after a marker without one | `1 failed` |
| Start with position `0` before a marker | `1 failed` |
| Keep whitespace at the start of the remaining text | `12 failed, 2 passed` |
| Replay the full text when a marker has no position | `3 failed` |

The source has none of these mutations.
The format checks, header removal, empty WAV refusal, cancellation, and late-error counter keep their tests.

## HA modes, destinations, and last-turn latency

Date: 2026-10-27 (UTC).

The client source pin is `b4a920241e4131df34df678de1faab5e9cec59b0`, with package version `0.0.0`.
HA local-only checks include HA fallbacks and speaker events, not server provider selection.
The server has its own local-only setting. The pinned health response does not show that setting.

Diagnostics show server destinations only after a turn uses them.
These checks are not a firewall. The conversation agent is external to the guarantee.

The first test run gave `14 failed in 0.41s` for missing configuration behavior.
A late speaker result also caused `TimeoutError` at the transcript-return bound.
HA gives the transcript at `final` and reads speaker metadata with a different, bounded read.

The checks use these commands from the repository root:

| Command | Result |
| --- | --- |
| `uv run --locked ruff check --no-cache .` | `All checks passed!` |
| `PRIVATE_DENYLIST="$PRIVATE_DENYLIST" uv run pytest tests/test_modes.py tests/test_diagnostics.py tests/test_sensor.py tests/test_config_flow.py tests/test_repairs.py -q` | `63 passed` |
| `PRIVATE_DENYLIST="$PRIVATE_DENYLIST" task check` | `649 passed`, clean format and lint checks, mypy found no issues in 21 source files |
| `task package-check` | `PASS packaging (local check, not Marketplace or HACS-default acceptance)` |
| `task ha-minimum` | `649 passed` on Python 3.14.2 with HA 2026.10.1 |
| `task hassfest` | `Invalid integrations: 0` |
| ASD-STE100 checker on `STRUCTURE.md`, `docs/configuration.md`, `docs/privacy.md`, and this file | No findings |

The full check also gave `PASS integration bootstrap`, `PASS CI`, and `PASS public data matches=0`.
The worktree and Git history secret checks found no leaks. The history privacy check gave exit 0.

Ten temporary mutations each caused one test failure:

| Mutation | Result |
| --- | --- |
| Use a local destination for a missing `iot_class` | `1 failed` |
| Let a cloud fallback use an override | `1 failed` |
| Let a refused TTS fallback run at use time | `1 failed` |
| Turn transcript storage on by default | `1 failed` |
| Remove the PyPI publication requirement | `1 failed` |
| Use unchecked audio-format fields in diagnostics | `1 failed` |
| Identify proxy latency as measured | `1 failed` |
| Remove per-turn destination records | `1 failed` |
| Remove the speaker result | `1 failed` |
| Replace the fallback end-decision source | `1 failed` |

The mutation runner writes the initial source bytes in `finally` and checks their equality.
The source has none of these mutations.

The checks have these differences from a full server trial:

- Transcript storage tests use the pinned client, a fake server, and SQLite export. They do not test the server store implementation.
- The server `profile` stays `unknown` because the pinned health contract does not supply it.
- Piper replaces the earlier Kokoro example. The local voice is `en_US-lessac-medium` at 22050 Hz.
- The packaging file list and its explicit test include the new `sensor.py` module.
- STT fixtures include speaker metadata and the fallback `end_decision` event. A configuration fixture supplies empty options.
- The fallback end-decision source is `ha_audio_end`, with proxy quality. It is not a server-detector measurement.
- Test event listeners use `homeassistant.core.callback`. HA runs a listener without that mark in a different worker, so a test could read the event list before the listener added the event. For this cause, one full run gave `assert 0 == 1` in `test_unexpressible_tts_stream_is_refused[second_format_after_audio]`. A check for no event was also not reliable when the event came late.

No hardware trial, cloud request, commit, or publication is part of these checks.

## Server selection with local only

The client source pin is `f6ac2d61da342dc962db446d9e9d5fab8f80ee95`.
The health decoder supplies the server `local_only` state and the configured destination map.
With HA local only on, server `local_only=true` and destination `local` are necessary for each STT and TTS function.
Missing fields, missing parts, `false`, `null`, `cloud`, and `unknown` select the fallback.
With HA local only off, healthy server functions keep their usual selection.

Tests use the pinned client decoder and audio methods with a fake HTTP and WebSocket peer.
Each refusal keeps its cause in the turn record, without transcript or reply text.
Diagnostics show the last health fields, and missing fields show as `not_reported`.
Speaker health does not select STT or TTS. The speaker result keeps its use-time check.
An option change updates the ledger without a restart.

The full local test suite gave `703 passed`.
Seven temporary source changes each caused a named test failure:

- Remove the server local-only check.
- Accept a missing server local-only state.
- Remove the part destination check.
- Accept an `unknown` destination.
- Remove the RIFF magic check.
- Remove text-producer cancellation from cleanup.
- Include a fallback entity ID in diagnostics.

Each subprocess puts the initial file contents back in `finally`.
The privacy checks use `$PRIVATE_DENYLIST` without a published local path.
These checks do not include a hardware trial, cloud request, commit, or publication.

## Health destination fields

Diagnostics include only `stt`, `tts`, and `speaker` in the health destination map.
Each value is `local`, `cloud`, or `unknown`.
Other keys and values are not in the diagnostic output.

The disclosure test uses the pinned health decoder with a fake HTTP peer.
Four synthetic content strings in map keys are not in the serialized diagnostics.
Correct STT, TTS, and speaker entries stay available.
Before the correction, the new tests gave `4 failed`.
After the correction, the diagnostics suite gave `6 passed`.
A temporary full-map copy caused the disclosure assertion to stop the test.

The subprocess puts the initial source contents back in `finally`.
The TTS protocol URL uses client revision `f6ac2d61da342dc962db446d9e9d5fab8f80ee95`.
Only historical records in this file use the previous pin.

## Device replay code

Synthetic tests check device-event refusals, recording hashes, run schema version 2, acoustic boundaries, paired transcripts, and completed operation records.
They check quiet tails, noise, clicks, missing sound, and truncated replies without a device.
They also check the 50-reply minimum, linear-interpolation percentiles, and the 100 ms proxy-error limit.

Smoke rows cannot satisfy acceptance validation.
Acceptance stays blocked until the corpus is frozen and the public recorder supplies turn identifiers, monotonic operation times, and an explicit completed flag.
The device trial, smoke run, and 50-reply calibration are `NOT RUN: hardware not available`.
No hardware calibration report contains invented values.

## Acoustic measurement limits

The last-voice marker uses the labelled sample and the fitted microphone offset.
The energy endpoint is only a cross-check, and uncertainty includes its permitted difference.
Reply boundaries use the noise floor and sustained regions, not a reply-peak percentage.
Short isolated sounds do not become reply boundaries, and uncertainty includes their possible voice intervals.

Capture timing starts with the first PCM byte and includes the requested buffer interval.
Each row has an explicit server-clock record with its offset, source, and uncertainty.
Local clock records must have a local-address check.
A named clock measurement is necessary for a remote record.
Proxy acceptance includes acoustic and clock uncertainty in the 100 ms bound.
The device trial, smoke run, and 50-reply calibration stay `NOT RUN: hardware not available`.

## Speaker identification and result deadline

Date: 2026-10-28 (UTC).

An empty speaker name with destination `local` gives no speaker destination row, event, or repair change.
The result increases `speaker_not_identified`, not the missing-result count.
The timing-event path applies the same rule when the server event has no name and destination `local`.
A cloud result without a name keeps its cloud destination and local-only check, without a speaker event.

After `final`, the speaker read has a 10.6 s deadline. Heartbeats do not extend it.
HA gives the transcript before the speaker result. Turn closure does not cancel the read.
A result after record expiry applies the local-only check and fires the event for a non-empty name.
Audio and timing results share the same check without duplicate policy counts for recent results.

One pending read for each satellite and eight for each integration limit connection use.
A new turn first cancels the previous read for that satellite.
At the integration limit, the oldest pending read stops first.
These cancellations increase `speaker_superseded`. Entity removal does not increase the missing-result count.

Tests use the pinned client decoder and fake WebSocket peers. A test clock controls time.
Cloud results at 1 s, 5 s, and 10 s cause the local-only repair.
The deadline, empty name, turn closure, record expiry, turn identity, and two connection limits have behavior assertions.
Temporary in-memory changes each caused a named test assertion failure. The unchanged-source control gave a satisfactory result.

The speaker suite and external mutation checks gave satisfactory results.
These results do not include a hardware trial, a cloud request, or publication.

Tests include cancellation before the read starts and during generator cleanup.
Each exit clears the pending owner and closes its generator.
A received result does not increase `speaker_superseded` during cleanup.
Timing results keep their timestamp and event type. A result for a different satellite does not change the turn or policy.

## Measurement reports and public operation records

The report code checks the forwarding baseline and the two turn settings with synthetic test records.
Rate intervals use two-sided 95% Clopper-Pearson intervals. Timing percentiles use linear interpolation.
Short replies have at most 60 characters. The default `safe` setting must satisfy the latency gate in the two reply groups.

The report shows `fast` results independently. It cannot replace `safe`.

Each replay trial has a row, also when the voice turn is not complete.
Missing transcript, intent, or operation test records stay in the denominator and cause an unsatisfactory gate result.
Smoke runs, unfrozen corpus records, tuning records, and unresolved recording hashes cannot satisfy acceptance.
Native-pipeline and synthetic results stay isolated from the forwarding baseline.

Public sensor attributes connect the voice turn ID to the actual conversation context and device ID.
These attributes contain no content and do not go into recorder history.
The operation validator compares service, target, and arguments with labelled expectations and public service-call records.
The completed flag and monotonic operation times come from the conversation handler and its callbacks.

Synthetic tests include satisfactory and unsatisfactory gate arithmetic, missing observations, and physical observations that an operator must make.
Temporary production changes each caused a named test assertion failure.
The unchanged-source tests gave satisfactory results.
The isolated virtual timer calls kept the same entity states before and after the test and cancelled their timers.
An announcement request without a voice satellite gave no announcement observation with a satisfactory HTTP response.

Speaker cleanup has a bounded close interval. Entity removal and a subsequent turn wait for pre-start cleanup.
A timing result recorded before the read ends prevents a missing or superseded count.
Subsequent results continue to apply destination policy without a change to earlier diagnostic counts.
Per-turn diagnostics show only the two permitted fallback-refusal values.

The [native-function procedure](testing/native-functions.md) gives the matrix and report commands for hardware trials.
Use its P0 report procedure after held-out replay, playback calibration, and the two server-path observations are complete.
Device replay, calibration, physical observations, and P0 acceptance are `NOT RUN: hardware not available`.
No baseline report contains invented measurements.

## Server TTS voices and isolated fallback selection

Date: 2026-10-29 (UTC).

The client source pin is `b3b1e16e933fb5e7567c059f80e16faf68ef7d35`.
The entity reads voices and the default voice from the latest health state.
The initial health read runs before entity and pipeline setup. The scheduled health read updates the same state.

Voice-list callbacks make no network request. Primary language tags select regional voices.
Full tags select that region or a generic voice.

Requests without a voice send no voice field through the pinned client.
Fake-server tests give server audio for this path, with and without a health voice list.
Explicit voices do not change. A refused voice starts fallback with that engine's selected or default voice.
The repair gives the voice ID and TTS entity, without reply text.
A satisfactory request with that voice or a subsequent voice list that includes it clears the repair.

The options flow lists only fallback-engine voices. An empty selection uses the fallback default.
Entries without the new option keep that default. Diagnostics give the server voice count and default voice ID, without reply text.

Command: `uv run --locked pytest tests/ -q`.
Result before this record: `1027 passed`.
An isolated base-source run with the regression tests gave `22 failed, 1 passed`.
The missing-voice assertion gave `assert ['voice-1'] == [None]` before the change.
The default-option assertion gave `assert None == {'voice': 'server-us'}`.

Four temporary source changes gave satisfactory syntax checks and each caused a behavior assertion failure:

1. Forward the fallback voice to the server: the missing-voice assertion gave a failure.
2. Remove the server default option: the default-option assertion gave a failure.
3. Remove the refused-voice repair: the repair-count assertion gave a failure.
4. Use the fallback voice list: the language-specific server-list assertions gave failures.

The unchanged-source control gave `22 passed`.
These checks use synthetic text and audio. They do not include a device trial or cloud request.

### Voice-repair checks and public health refresh

Date: 2026-10-29 (UTC).

The entity checks unknown-voice repair issues one time for each new health object.
Two reads of the same health object and a voice-list query do not delete registry entries again.
A changed health list clears a repair when its voice is available again.
The runtime has `refresh_health` as a public method. Setup and maintenance use that method without a change to the health schedule.

Each regression test gave an assertion failure before its change.
An isolated base-source run with the two tests gave `2 failed`.
The repeated-deletion assertion gave `assert 3 == 1`. The public-method assertion gave `assert False`, with `callable(None)`.

Two temporary source changes gave satisfactory syntax checks, then caused the same assertion failures:

1. Remove the health-identity guard: the repeated-deletion test gave `1 failed`.
2. Use the private health method: the public-method test gave `1 failed`.

The unchanged-source control ran these two tests and the two refused-voice recovery conditions.
Command in the isolated control, with the integration test environment:
`python -m pytest tests/test_tts_voices.py::test_voice_repair_sweep_runs_once_per_health_object tests/test_tts_voices.py::test_public_health_refresh_updates_cache_on_schedule tests/test_tts_voices.py::test_unknown_voice_falls_back_and_repair_clears -q`.
Result: `4 passed`.

### Voice-list content and repair cleanup

Date: 2026-10-29 (UTC).

The repair-check key contains each voice ID, name, and language, plus the default voice ID.
The key compares content, not health-object identity.
Independently decoded health objects with equal voice data do not cause the same registry deletion again.
Changes to an ID, a name, a language, or the default voice ID each cause a new check.
The check clears the repair when the list includes its voice again.

Before the content key, the equal-response test gave `assert 2 == 1` for the registry deletion count.
The result was `1 failed, 4 passed`. The four satisfactory results checked changes to each key field.
A temporary change back to an identity key gave a satisfactory syntax check, then `1 failed` with the same assertion.

The unchanged-source control also checked the two refused-voice recovery conditions.
Command in the isolated control, with the integration test environment:
`python -m pytest tests/test_tts_voices.py::test_voice_repair_sweep_runs_once_per_voice_list tests/test_tts_voices.py::test_voice_metadata_changes_trigger_repair_sweep tests/test_tts_voices.py::test_unknown_voice_falls_back_and_repair_clears -q`.
Result: `7 passed`.

## Current HA test version

Date: 2026-10-29 (UTC).

The current CI member and locked development environment use HA `2026.10.4` and test package `0.13.375`.
The minimum member keeps HA `2026.10.1` and test package `0.13.372`.
The integration minimum stays at HA `2026.10.1`.
Historical source records and isolated-instance tools keep their recorded HA versions.

The installed HA `2026.10.4` wheel gives these component requirements:

| Component | Exact requirements |
| --- | --- |
| `conversation` | `gazetteer-matcher==1.1.0`, `hassil==3.12.1`, `home-assistant-intents==2026.10.6` |
| `tts` | `mutagen==1.48.1` |
| `ffmpeg` | `ha-ffmpeg==3.2.2` |
| `assist_pipeline` | `pymicro-vad==1.0.1`, `pyspeex-noise==1.0.2` |

The seven pins agree with these requirements. Their values do not change.
The lockfile keeps the two source-build hashes without a change.
No production code changes are necessary.

Before the version update, the two new current-member tests gave `2 failed`.
After the update, the CI tests and public-interface contract tests gave `65 passed`.
The contract files are `tests/test_pipeline_contract.py` and `tests/test_tts_lookup_contract.py`.
They check public exports, signatures, documented entity types, and the permitted private TTS helper.
A full current-member run with `uv run --locked pytest tests/ -q` gave `1035 passed` before this record.

A scratch workflow kept the previous current HA version with the new test-package pin.
The checker gave `FAIL CI HA matrix` and exit 1. The unchanged workflow gave `PASS CI`.
The regression test writes only the scratch workflow, not the repository workflow.
These checks do not include a device trial, cloud request, commit, or publication.

### Current-version checks in project and task files

Date: 2026-10-30 (UTC).

The CI checker compares the development test-package pin with the current matrix member.
It also checks the HA versions in the `check` task description and string commands.
The description must state an HA version. Each stated version must agree with the current matrix member.
The minimum task keeps its different HA version without a change.

Three scratch mutations keep the previous plugin pin, state the previous HA version in the task description, or add the previous HA command pin.
On the committed checker, the tests gave `3 failed` because none of those mutations caused a refusal.
After the check, the CI test file gave `58 passed`.
Each mutation causes a named failure for its project or task file.
Each test first checks the unchanged scratch files, then changes only its selected field.

This check does not read README and design prose.
Their tested-version sentences have no structured version fields.
A sentence-specific check can change with wording, not only with versions.
The checker reads TOML and YAML fields. It checks versions after `HA` and `homeassistant==` in the current task.

## Public documentation checks

Date: 2026-10-29 (UTC).

The public documents give the integration entity types, fallback voice rules, client publication requirement, and current CI commands.
The design keeps the corrected command-start guard and identifies pre-roll as a firmware design that awaits review, off by default.
The Deepgram record distinguishes the 90-day metadata retrieval window from longer summarized usage storage.
The design distinguishes Apache-2.0 integration and server code from GPL-3.0-or-later firmware component code.
Dated research findings and earlier verification entries keep their historical scope.
No device result or release claim follows from this documentation check.

The documentation contract checks ran from the repository root:

```sh
uv run --locked pytest tests/test_package.py tests/test_public_tree.py tests/test_pipeline_contract.py tests/test_marketplace.py tests/test_native_matrix.py tests/test_device_replay.py tests/test_test_environment.py -q
```

Result: `296 passed`.

The full checks for these documents use `task check`, `task ha-minimum`, `task package-check`, and `task hassfest`.
The current and minimum HA test runs each gave `1038 passed`. The packaging check gave `PASS packaging`.
Hassfest gave `Invalid integrations: 0`.
They also use the ASD-STE100 checker, the public-tree checker with an external private denylist, and `git diff --check`.
These checks do not measure device playback or satisfy a P0 or P1 acceptance gate.

## Turn-audio history in replay reports

Date: 2026-10-30 (UTC).

The report uses the microphone-open timestamp minus `data.pre_roll_ms` for the start of turn audio.
The `mic_to_speech` step uses this audio start and keeps the event quality and uncertainty.
The `wake_to_mic` step keeps the actual microphone-open timestamp.
Replay waits for that event before command playback and keeps the history length in exported events.
Acoustic command times come from external microphone capture, not this event.

A missing history field means 0. Other values must be integers from 0 to 1000, only on `mic_open`.
Invalid history causes refusal, also on trials that are not complete.
Native matrix checks do not calculate the audio start.
The integration ledger keeps event timestamps and does not calculate the audio start.
The public sensor measures end-decision to playback-start latency and stays unchanged.

The initial regression command was:

```sh
uv run --locked pytest tests/test_report.py tests/test_device_replay.py -q -k 'history or audio_start'
```

Result before the change: `20 failed, 6 passed`.
History turns gave `NEGATIVE_TIMING_STEP: mic_to_speech`.
Invalid history values did not cause refusal.

The report and replay checks after the change were:

```sh
uv run --locked pytest tests/test_report.py tests/test_device_replay.py -q
```

Result: `215 passed`.
Tests include 300 ms and 1000 ms of history, 0, and a missing field.
A scratch mutation that ignores history gave `2 failed, 2 passed`.

The full checks use these commands with the external private denylist:

```sh
task check
task ha-minimum
task package-check
task hassfest
git diff --check
```

The current and minimum HA test runs each gave `1065 passed`.
The packaging check gave `PASS packaging`. Hassfest gave `Invalid integrations: 0`.
The canonical public-tree privacy check gave `PASS public data matches=0`.
The documents also use the ASD-STE100 checker.
These synthetic checks do not measure device playback or satisfy a P0 or P1 acceptance gate.

## Client DNS recovery pin

Date: 2026-11-01 (UTC).

The client source pin is `c3aadd35f9f0e439508c1d62c31da3250a9d99f7`.
The development source, lock, minimum-HA task, CI command, and pinned document URLs use this revision.
The `uv lock` command made the lock.
Earlier verification records and source-reference comments stay unchanged.

The client export file and public `AssistLiveClient` signatures agree with the previous pin.
The DNS recovery path uses the supplied HA session and retries one time.
The request, event, export, and audio error handlers agree with the previous pin.
An unsuccessful retry gives `ProtocolError` through these handlers.
No integration runtime code change is necessary.

The TTS position test supplies the session timeout field in its test double.
Its assertions agree with the previous test.

The timing check uses:

```sh
uv run --locked pytest tests/test_config_flow.py -q -k client_timing_history
```

Result: `8 passed`.
The client event parser accepts microphone-open events with no history field and with 0, 300, or 1000 ms of history.
Invalid history values use the same retry counter and interval as other invalid timing data.
They do not change the event cursor or the ledger.

The stale-pin check uses a scratch CI workflow with the previous client revision.
It gives exit code 1 and identifies the CI client pin.
The current workflow gives `PASS CI` and exit code 0.
A scratch mutation that removes event validation gives `4 failed, 4 passed` in the timing check.
The checks use the external private denylist and these commands:

```sh
uv run --locked ruff format --check .
uv run --locked ruff check --no-cache .
task check
task ha-minimum
task package-check
task hassfest
```

The current and minimum HA test runs each gave `1073 passed`.
The packaging check gave `PASS packaging`. Hassfest gave `Invalid integrations: 0`.
The changed Markdown files also use the ASD-STE100 checker.
The checks include the canonical public-tree privacy command and `git diff --check`.
These checks do not measure physical device playback or satisfy a P0 or P1 acceptance gate.

## Fault and native-function runner

The fault classifier first gave a missing-module test failure.
The classifier compares transcripts with labelled text and operation logs with `expected_operations`.
It refuses truncated actionable text, unlabelled operations, missing observation records, and missed fault points.
An empty result must have a selected-intent record and a complete empty operation log.

The four fault points have driver tests for each point.
Mutation tests include truncated text, trusted result flags, missing records accepted as empty, and voice-only stops.
The M16 tests include numerical boundaries, stale and overlapping turn identifiers, matrix text, and the last-voice-to-first-TTS-byte step.
Two concurrent simulated satellites use HA audio pipelines with different devices, contexts, turn IDs, and timer operations.

The simulated runner uses the public HA WebSocket API and checked corpus audio.
The optional temporary test pipeline has cleanup tests for usual and error exits.
It does not replace a satellite's selected pipeline.
The runner starts the test server after each fault and checks its health.
Virtual matrix rows and unobserved device rows stay in different lists.

Hardware faults, native-device observations, and P1 acceptance stay `NOT RUN` without hardware records.
Simulated output stays external to this repository.

## Turn parents and fallback causes

The current client source pin is `5ac300bca5b4d49984411dcd468a3a44d6296473`.
The source declaration, lock, minimum-HA task, CI command, and current protocol URLs use this revision.
The manifest keeps `assist-live-client==0.0.0` because the client version did not change.

The parent tests include server acceptance, `playback_end`, the strict 10 s limit, superseded turns, restart, and `tts_only` follow-ups.
The close time uses the last event of the turn, not the next turn's open time.
The fallback tests use error fakes and the pinned HTTP/WebSocket client.
They check the event `reason`, per-value diagnostic counts, and logs without content.
The diagnostic destination rows use the same `reason` values as the events.

The internal `server_refusals` policy records keep their earlier names. Those names are not event `reason` values.

The supersede tests hold a server-open request while a new turn opens.
The superseded STT request gives an empty result. The superseded TTS request stops with `HomeAssistantError`.
These requests do not start a fallback.
Scratch mutations check the close time, parent eligibility, playback-end condition, `reason` mapping, and the two supersede guards.

## Current server health in diagnostics

Date: 2026-11-01 (UTC).

Diagnostics show current server health and last known server values in different fields.
The lifecycle tests include an outage after success, no satisfactory check, and recovery.
The failure conditions include timeout, socket error, and an unhealthy response.
They check the UTC time and the response values from the last satisfactory check.
The last known values use a different snapshot because per-turn checks also change the ledger cache.

The new tests gave `5 failed` before the repair because `server_healthy` was missing.
The diagnostics, local-only, and voice tests then gave `86 passed`.
The mutation checks gave failures for cached health, an unchanged recovery time, and destination allowlist bypasses.
The response fields are only in `server_last_known`, not top-level fields.
The reader tests use the new paths with unchanged assertions.

The necessary checks are Ruff format and lint, `task check`, `task ha-minimum`, `task package-check`, and `task hassfest`.
They also include the ASD-STE100 checker, the canonical public-tree privacy command with history, and `git diff --check`.
These checks do not measure physical device playback or satisfy a P0 or P1 acceptance gate.

## Fault-runner record correction

The earlier sentence that an empty result must have a selected-intent record is incorrect.
HA 2026.10.3 `default_pipeline.py:472-475` reports `stt-no-text-recognized` before `stt-end` and before the conversation agent runs.
The fixture uses the error and end events from `run.py:255-273`, not an invented intent.

An empty-safe trial has this same-run error and a recorded turn ID.
It has no agent record and complete empty operation lists.
Its end time is at or before the fallback deadline.
Without that cause, missing transcript, intent, or operation records give an unsatisfactory result.

`acceptable(trial)` has one parameter, the trial record.
The truncated-action test uses an actual transcript and one operation, not the plan's flag-only example.
Cleanup tests include cancellation during the run and delete, delete timeouts, and a temporary pipeline in the initial list.
Only non-simulated commands with `--check` can write repository JSON reports.
The shared `tools.metrics.rate` function has one owner for report and fault counts.
No live bench trial is part of these repair checks.

## Shared rules to compare results and fault cleanup

The P1 `accuracy` gate, word error rate, and fault classifier share `tools/result_text.py:words`.
The `accuracy` gate and fault classifier share `tools/test_environment.py:intent_matches`.
The text rule changes English cardinal numbers to digits but keeps different words as errors.
The intent rule compares labelled slots, ignores HA area and floor context, and gives omitted parts of a time the value 0.
The wrong-operation gate compares operations without a change to their values.
The 250 corpus records have 0 changed token lists with the new text rule.

Before implementation, the regression tests for text and cleanup gave 17 failures and 3 satisfactory controls.
The text tests include all cardinal values from 0 through 999999, hyphens, `and`, ordinal words, and mixed text.
Smoke-derived fixtures include numbers in words, HA context slots, and omitted time parts with value 0.
The recorded `a` versus `the` difference stays an error.

The cleanup tests use a local fake HA with a short WebSocket heartbeat.
They check a continuous control reader, new authenticated cleanup connections, and recorded errors for each unsatisfactory delete.
Two unsatisfactory deletes give an error with the pipeline ID.
Cancellation and read-back checks stay active.
These checks do not include a live bench run or a hardware acceptance result.

Four scratch mutations remove number conversion, compare HA context slots, use only the control socket, or discard delete errors.
Each mutation compiles and causes a named test failure.
The same six tests give satisfactory results without those mutations.
The necessary checks are Ruff format and lint, `task check`, `task ha-minimum`, packaging, hassfest, privacy, `git diff --check`, and STE.

### Spoken hundred values and report methods

The review regression tests gave 12 failures and 22 satisfactory controls before the repair.
The number rule accepts `nineteen hundred`, `twenty-two hundred`, and `fifteen hundred and five`.
It also accepts these values after `thousand` when the total is at most 999999.
`nine nine nine` stays three numbers. Ordinal words and `an hour` stay words.

The tests compare 9900 spoken timer values with their standard cardinal numbers.
Each pair has the same numeric value.
A different number or an added `the` stays different.
The report gives lowercase, punctuation removal, English number words as digits, and Levenshtein distance on those tokens in `methods.words`.
The CLI test reads this field from an accepted P1 JSON report.
The related tests gave `253 passed` after the two repairs.

## Background timing events

Date: 2026-11-02 (UTC).

Before the repair, the regression tests gave `8 failed` on the unchanged production source.
Hanging event requests blocked STT fallback results, TTS stream ends, and turn opens.
The two event sources kept more than 512 pending events. Three send-error classes removed the event after a send failure.
The same tests gave `8 passed` after the repair.

The sender tests use a controlled clock and event barriers, not real-time sleeps.
They check the 2 s request limit, failure retention, health-gated retry, event order, and queue overflow during a request.
They also check that events wait for a satisfactory server open and survive expiry of the local turn record.
The HA entry test calls `async_unload_entry` with a hanging sender and checks cancellation.
It then reloads the entry and calls `async_unload_entry` again.
Integration shutdown discards pending events without a last send.

The event-payload tests drain the background sender with a bounded test helper before they examine sent events.
The payload and order assertions stay unchanged. Fallback-reason tests capture events at queue insertion, also for turns without a server open.
The restart-marker path stays in startup before platform setup, not on an STT or TTS turn path.

The necessary checks are Ruff format and lint, `task check`, `task ha-minimum`, packaging, hassfest, privacy, `git diff --check`, and STE.
These synthetic tests do not give a live fault result or a P0 or P1 acceptance result.

Four scratch mutations add the awaited STT flush, remove the request timeout, discard an event after failure, or remove the queue limit.
Each mutation compiles and gives one named test failure. The unchanged scratch control gives `14 passed`.

### Isolated bench check

One bench trial stopped the server during a labelled voiced word.
The fallback gave its result about 4.583 s after turn start. Pipeline `stt-end` followed after about 0.3 ms.
The handoff compares a Docker log timestamp with the probe UTC clock, so the sub-millisecond value is approximate.
The handoff is less than 1 s. The turn is less than 20 s.

A background send had a failure about 5.634 s after turn start.
The next satisfactory maintenance health check occurred at 14.328 s.
The server received the three pending events in order from 14.343 s through 14.345 s.
The server store has the opened turn and its `fallback_used`, `end_decision`, and `stt_final` integration events.

After the trial, all 14 installed integration files and the worktree files had equal source hashes, without the temporary timing logs.
HA restarted. One fault-free turn has a server Parakeet result and no fallback event.
The server is healthy, and loggers are at warning. The pipeline list did not change.

The bench used no physical-device operation. This single fault trial does not satisfy P0 or P1 hardware acceptance.

## Fault runner and append-only records

The fault runner downloads public integration diagnostics before and after each trial.
The classifier accepts one recorded fallback cause for `before`, `speech`, and `pause`, and no fallback for `after-final`.
The test stop and recorded fallback cause have different fields.
The deadline is 20 s from `run-start`, with no CLI override.
The runner measures stop latency and plans the stop end at 25% of the labelled window.
It rejects a stop that ends at a sample not in the window.

The initial regression run gave 25 failures and 7 satisfactory controls before the repair.
The related suites then gave `240 passed`.
Tests use a fake clock, fake stop latency, public diagnostic responses from a local test server, and disposable Git repositories.
No live bench run or hardware acceptance result is part of this change.

The new records check runs in `task check` and CI.
It rejects changed, deleted, or new lines before the end of the previous record, and names those lines.
The historical sections `Fault and native-function runner` (`b728cdb`) and `Turn parents and fallback causes` (`0cb075d`) stay in their initial positions.

### Trial-specific fallback cause

The fault classifier reads the fallback cause from the trial's own diagnostic turn row and its `stt_fallback` destination.
The aggregate delta is a consistency check, not the cause source.
A different turn, a TTS-only cause, or a different aggregate delta gives an unsatisfactory result.
Diagnostics include the same content-free `turn_id` as the latency sensor attribute.
The integration change adds only that field to each diagnostic turn row.

Before the repair, the runner tests gave 9 failures and 3 satisfactory controls on `3bd285d`.
The diagnostic correlation test also gave a failure before the repair.
The tests include different turns, TTS-only causes, correct STT causes, and aggregate mismatches.
The cleanup test does not supply the removed deadline argument.
No live bench run is part of this repair.

## Report measurement rules

The regression tests gave 15 named failures on unchanged code from `65d6e69`.
The tests include replay and pause sets, endpoint uncertainty, calibration,
missing-event counters, sentence timing, and test-only pipeline observations.

Six syntax-valid changes in disposable copies each gave a named test failure:

- Accept mixed sets in a timing criterion.
- Use 0 for unknown estimate uncertainty.
- Ignore device clock uncertainty in calibration.
- Ignore `loss_present` in completeness.
- Use the opposite sentence margin sign.
- Use a test-only event as a measurement endpoint.

The sentence fixtures measure time from server text receipt.
They check margins of 0, -50, and -200 ms, two stops, and 200 ms of full stop time.
This is a server playback model, not a measured device result.
The new sentence events are necessary in the pinned client before end-to-end input can run.

The replay runner records counters before and after its samples.
It waits 1000 ms before the end snapshot for late events.
Missing counters or unknown times when a counter went back to 0 make completeness unsatisfactory.
The fault runner ends at intent and marks its pipeline observations as test-only.
Its TTS start value is `not_run`.
No live bench call or hardware acceptance result is part of this change.

## Spoken reply prompt

Date: 2026-11-02 (UTC).

The [spoken reply design](design.md#spoken-replies) gives the rules for a prompt part for satellite requests through the Assist API.
Installed HA 2026.10.1 and 2026.10.4 source gives the same public interfaces:

- `components/llm/__init__.py:39-44` gives `LLMTools` with `tools` and `prompt`.
- `components/llm/__init__.py:47-57` gives the callback platform protocol.
- `components/llm/__init__.py:78-99` gets platform results and puts their prompt parts together.
- `components/llm/__init__.py:145-155` puts the prompt into the Assist API instance.
- `helpers/llm.py:97-120` gets the API instance through `async_get_api`.

Tests call HA's `async_get_api` and use HA loader discovery without an `llm` manifest dependency.
They check requests from two loaded entries, entries that are not loaded, other devices, requests without a device, and a different API.
The platform uses the public device and entity registries and adds no tools.
The contract test checks the prompt result type and callback signature on the two HA versions in CI.

Before the platform was available, the new tests gave `3 failed, 5 passed` on unchanged implementation code.
The failures named `satellite_prompt_missing`, `loaded_entry_prompt_missing`, and the missing platform import.
The initial eight tests then gave satisfactory results on each HA version.

Four changes in disposable copies each gave a named assertion failure:

- A prompt for all devices: `non_satellite_prompt_leak`.
- No API check: `other_api_prompt_leak`.
- No entry load-state check: `unloaded_entry_prompt_leak`.
- No question rule: `question_rule_missing`.

These checks do not show that an agent follows the prompt.
No live agent, device, or bench test is part of this record.

## Integration measurement receipts

The client pin is `7ab511c8140b5ed49a51b0af789447b89c958229`.
The initial regression run on `311f984` gave 12 failures and 20 satisfactory controls before the repair.
The tests include server and fallback ownership, receipt names, fallback codes, refused-event removal, and late turn opens.
A real-client HTTP test checks the pinned models and the initial open time.
Signature checks examine the 15 public client call interfaces that the integration uses.

Five syntax-valid changes in disposable copies each gave a named assertion failure:

- Send server-path `stt_final` with no HA receipt.
- Stop the pending list after a refused event.
- Remove `opened_utc_ns` from the turn open request.
- Send a pending event before its late turn open.
- Stop the pending list after a refused late open.

More tests found an audio receipt that waits for HA output and a missing fallback-continuation byte event before their repairs.
Queue tests also found duplicate recovery opens and duplicate removal counts before their repairs.
The repaired receipt and parent-turn suites gave `69 passed`.
Superseded turns keep an accepted server open only until the closed-turn limits release it.
Their events do not start audio or fallback and do not open the turn a second time.

A real-client HTTP test checks refused late opens with a stored turn and a missing turn.
The two conditions gave the named assertion failure before the repair.
Each queued event then gets its own server check. Refused events increase the removal counter, not the accepted events.
Diagnostics count the removed refused open in `turn_opens_dropped`, not in the timing-event counter.

No live bench call, deployment, or hardware acceptance result is part of this change.

## Failure timing owner boundary

The server at `7ab511c` accepts integration `stt_failed` and `tts_failed` only after a stored `fallback_used` for the same part.
A destination row alone does not select this path.
Failures without that accepted marker stay in local diagnostics, with no refused failure event or increase in `timing_events_dropped`.

On `f2a8360`, the owner-boundary matrix gave `10 failed, 8 passed` before the repair.
It uses the pinned client's `STAGE_OWNERS` table.
It checks no destination, a server destination, and a fallback destination, with no marker, a same-part marker, and an other-part marker.
Two more failures before the repair showed that a refused fallback marker must keep its pending failure event local.
The related suites then gave `163 passed`.

A scratch probe ran the actual server app, SQLite store, registry, and pinned client in-process.
The command `.venv/bin/python "$PROBE" "$RUNROOT"` uses the probe script and its new scratch directory.
The same 18 conditions gave `8/18 passed` before the repair and `18/18 passed` after it.
No server dependency or external source path is part of the integration test environment.

A syntax-valid mutation used the previous destination-based guard.
Two tests gave the named assertion failure `fallback failure missing despite stored same-part fallback`.
No deployed server, HA test instance, or hardware test is part of this repair.

## Counter start time and safe turn open

Each new ledger sets `counters_since_utc_ns` with its counters at 0.
Diagnostics give that same time until setup or reload makes a new ledger.
Tests use the actual diagnostics function and HA setup, maintenance, options, reload, and `async_unload` paths.
The two readers, `measurement.capture_loss` and `fault_runner.fallback_snapshot`, read the payload.
The tests check a counter difference with the same start time, a reload, and an older payload without the start time.

On `7c9eeda` source with the new test files, `uv run --locked pytest tests/test_run_loss.py tests/test_receipt_contract.py -q` gave `6 failed, 112 passed` before the repair.
The named failures were `diagnostics_counter_start_missing` and `counter_start_is_utc_ns`.
The same command after the repair gave `118 passed`.
Three syntax-valid mutations in scratch copies each gave one named failure:

- No start time in diagnostics: `diagnostics_counter_start_missing`.
- A new start time on each read: `counter_start_stable_between_reads`.
- The same start time after reload: `counter_start_renewed_on_reload`.

The client pin is `8f9c620c376fe8f4b39b6039477b5247833e80fe`.
Only the client source and its project declaration changed in `uv.lock`.
All 15 public client call signatures agree with the previous pin: parameter `kind`, `default`, `annotation`, and `return_annotation` values.
The 15-name contract test also gave `15 passed`.

An HTTP test with the actual client stores an open, drops its response, and accepts a retry with the same values.
The server gets the turn events in order, and `turn_opens_dropped` stays at 0.
This test also gives a satisfactory result with the previous client pin because the server owns the retry behavior.

A scratch probe uses the actual ledger, pinned client, server app, registry, and SQLite store.
It uses server source from `git archive` at `3905140` and `8f9c620`.
The command is `.venv/bin/python "$PROBE" "$SERVER_SNAPSHOT" "$EXPECTED_DROPS"`.

If HA does not receive the first response, `3905140` gives open statuses `200, 409` and counts one dropped open.
The same test at `8f9c620` gives `200, 200` and counts 0 dropped opens.
The two versions store `stt_final_received` and `tts_first_text` with no dropped timing event.
At `8f9c620`, a different open gives `409`, and the client keeps `ProtocolError(kind="refused")`.

No bench change, deployment, or hardware acceptance test is part of this change.

## STT name hints

Date: 2026-11-02 (UTC).

```sh
uv run --locked pytest tests/test_stt_hints.py tests/test_stt_hints_contract.py -q
```

The first run on `7e0cd6e` gave `12 failed, 3 passed` before implementation.
The named failures included `hint_builder_missing`, `setup_sends_each_satellite`, `one_debounced_send_per_satellite`, and `digest_mismatch_resends`.
The completed tests gave `20 passed` on HA `2026.10.4` and HA `2026.10.1`.
They use the HA test harness and the pinned client with an HTTP test server, without a server-package dependency.

The tests check normalization, area names first, aliases, duplicates, the 500-name limit, and overflow diagnostics.
Two digest vectors check the empty list and three names with UTF-8 text.
Runtime tests check setup, all three change sources, one shared debounce timer, its restart, server restart recovery, and a change to `stt_hints=false`.
They also check failure counts, last-send times, integration shutdown, and a completed fallback turn while a hint request waits.

The privacy test captures all loggers at DEBUG and reads diagnostics, repair issues, and timing-event data.
The test server gives an error with a synthetic name. The log contains only `ProtocolError`, not that name.
Four syntax-valid mutations in scratch copies each gave a named assertion failure:

| Mutation | Assertion |
|---|---|
| Send with `stt_hints=false` | `unsupported_server_never_gets_names` |
| Remove the lower-case step | `normalized_names_and_area_priority` |
| Ignore digest differences | `digest_mismatch_resends` |
| Add names to diagnostics | `hint_name_private_in_all_debug_logs_and_diagnostics` |

The non-public HA interfaces are `exposed_entities.async_should_expose`, `exposed_entities.async_listen_entity_updates`, and `intent.async_get_entity_aliases`.
One module contains these calls. Their signature and behavior contracts run on the two HA versions.
The contracts check default and explicit Assist exposure, `COMPUTED_NAME`, aliases, legacy entities, update notification, and unsubscribe.

The client pin is `8339feea795eac71008cbaa3f8046706a14602b6` in all CI-enforced carriers.
Only the client source and its project declaration change in `uv.lock`.
Of the 15 earlier public client names, 14 keep the same signatures. This includes each parameter's type and default value.
`HealthCapabilities` keeps its earlier parameters and adds only `stt_hints=False` and `stt_hints_by_satellite=None`.

No bench change, deployment, cloud request, or hardware acceptance test is part of this change.

## Fallback engine options after setup

Date: 2026-11-02 (UTC).

The [fallback configuration contract](design.md#components-and-turn-flow) lets an operator change the fallback entities and voice after setup.
The first options tests on `64851f0` gave `8 failed` on HA `2026.10.4` and HA `2026.10.1`.
The options step had no fallback entity fields.

```sh
uv run --locked pytest tests/test_options_fallback.py -q
```

The completed options tests gave `16 passed` on each HA version.
They use the HA config-entry and options-flow test harness with synthetic entities and audio.
They check the next STT and TTS requests after a fallback entity change.
They also check the new voice list, refusal of a voice of the previous engine, and a second voice check before save.

Setup and options refuse missing engines and assist-live entities through the same checks.
The tests check cloud refusal with local only on and local decisions for the selected entity IDs only.
A loaded engine with an unavailable entity state stays selectable.
Unchanged entities keep one options step. Mode and voice changes do not reload the integration or stop the current turn.

Three mutations in different scratch copies each gave a named assertion failure on the two HA versions:

| Mutation | Assertion |
|---|---|
| Read the STT fallback from entry data again | `next STT turn uses selected fallback` |
| Remove assist-live refusal from options | `assist-live fallback is refused in each options field` |
| Remove the voice check before save | `voice is revalidated against the new engine before save` |

No bench change, deployment, cloud request, or hardware acceptance test is part of these checks.

## Fault runner with HA pipeline events without data

Date: 2026-11-02 (UTC).

HA sends `data: null` for some pipeline events, for example `run-end`.
The fault runner read `data` of each event as a mapping, and a trial with the Wyoming fallback STT engine stopped with `AttributeError` in `pipeline_observations`.
After the change, the runner records `{}` for an event without data. It also reads `intent_output` and `chat_log_delta` as empty when they are not mappings.

```sh
uv run --locked pytest tests/test_fault_runner.py -q -k without_data
```

On `fcc3030`, this test gave `1 failed` with `AttributeError`. After the change, this test and the other fault-runner tests give no failure.

## Fault results against the same STT engine

Date: 2026-11-03 (UTC).

The fault runner compares each transcript with a no-fault baseline from the same STT engine for the complete recording.
The diagnostic turn row selects the engine, not the fault `stage` or prompt text.
A missing or unsatisfactory baseline makes the trial `unavailable`.
Intent, operations, fault cause, the actual stop window, and the 20 s deadline keep their checks.

The server baseline uses the same pipeline as the trials.
The fallback baseline uses public `POST /api/stt/{entity}` for the configured fallback entity.
HA `2026.10.1` and `2026.10.4` declare this authenticated interface in `homeassistant/components/stt/__init__.py:262-312`.
Lines `380-422` read `X-Speech-Content`. Lines `306-309` give the raw audio stream to the engine.

The runner reads the fallback entity from an initial public options response, then deletes the flow without a submission.
Tests show byte-identical options before and after the actual HA options flow.

For voice stops, the runner subtracts the measured stop latency from the window midpoint and keeps a margin from each edge.
The margin is the larger of that latency and one audio frame.
A window too short for the margin gives `unavailable` without a fault.

Before the repair on `9cf62b9`, the new tests gave `12 failed, 2 passed`.
After the repair, `uv run --locked pytest tests/test_fault_runner.py tests/test_fault_cleanup.py -q` gave `204 passed`.
`uv run --locked mypy` gave no issues in 33 source files.
Scratch mutations gave named assertion failures: use of the prompt, the other engine's baseline, and a stop at the window edge.
No bench trial ran for this change. These unit results do not prove hardware acceptance.

## Correct transcripts for replay

Date: 2026-11-03 (UTC).

Two model families transcribed all 250 complete Timers and Such replay recordings without name hints.
The audio paths and complete WAV hashes gave satisfactory results from `tools/corpus.py:check_audio` before each run.
The two engines used `resolve_audio` to select the files.
No recording, prompt, intent, partition, or corpus-freeze record changed.

The agreement rule is `tools/result_text.py:words`, not equality with the source prompt.
The data file is `tests/data/correct_transcripts.jsonl`.
Its SHA-256 is `c73c94a1d5106bb93cbc0a2b234a06fe0dd6996066d402c0f820ff9e32be25da`.
`tests/data/correct_transcripts.sha256` records this pin independently from the unfinished corpus freeze.

| Partition | Recordings | Engines agree | Needs listening | Agreed text different from prompt |
|---|---:|---:|---:|---:|
| All | 250 | 221 | 29 | 42 |
| `tuning` | 50 | 45 | 5 | 11 |
| `held_out` | 200 | 176 | 24 | 31 |

The 221 agreement rows have `source=engines_agree` and `status=final`.
The 29 other rows have `source=null`, `correct_transcript=null`, and `status=needs_listening`.
No row claims a person's listening decision.
The self-contained review page contains those 29 recordings.
The `accuracy` gates stay unavailable for measured recordings without a correct transcript with `status=final`.

### Engine identities

Parakeet used the server's complete-buffer `_decode_final` with its default beam search and no name hints.
Its code commit is `35b715c6dc46d8e390890caf2a0bc6bdb1b067fa`.
The source came from `git archive`, not the server's working files.
The model is `nvidia/parakeet-tdt-0.6b-v2`, with CPU int8 ONNX files.

Whisper used `Systran/faster-whisper-large-v3` at model revision `edaa852ec7e145841d8ffdb056a99866b5f0a478`.
The installed `faster-whisper==1.2.1` release has source commit `65882eee9f5cdbeeb2d877f1131d48cf241b327d`.
The release tag resolves to that commit in the upstream repository.
Its settings were CPU int8, `cpu_threads=4`, `num_workers=1`, beam size 5, English, and temperature 0.
VAD, previous-text context, prompts, and name hints were off.

The shared scratch runtime had `onnx-asr==0.12.0`, `onnxruntime==1.31.0`, `numpy==2.5.4`, `ctranslate2==4.8.4`, and `tokenizers==0.23.3`.
The first data row has `kind=engines` and keeps the two engine identities, settings, and model file hashes below.
Recording rows name those engines. The file pin includes the header and all recording rows.

| Engine | File | SHA-256 |
|---|---|---|
| Parakeet | `config.json` | `666903c76b9798caf2c210afd4f6cd60b08a8dbf9800ec8d7a3bc0d2148ac466` |
| Parakeet | `vocab.txt` | `ec182b70dd42113aff6c5372c75cac58c952443eb22322f57bbd7f53977d497d` |
| Parakeet | `encoder-model.int8.onnx` | `3e0581fda6ab843888b51e56d7ee78b6d5bc3237ec113af1f732d1d5286aa155` |
| Parakeet | `decoder_joint-model.int8.onnx` | `a449f49acd68979d418651dd2dcb737cc0f1bf0225e009e29ee326354edbf7d3` |
| Whisper | `config.json` | `a9306624f5ec14270a014b647e5c316b6e03a662c369758d1b90697a7b0655b9` |
| Whisper | `model.bin` | `69f74147e3334731bc3a76048724833325d2ec74642fb52620eda87352e3d4f1` |
| Whisper | `preprocessor_config.json` | `7ccc62c6f2765af1f3b46c00c9b5894426835a05021c8b9c01eecb6dfb542711` |
| Whisper | `tokenizer.json` | `6d8cbd7cd0d8d5815e478dac67b85a26bbe77c1f5e0c6d76d1ce2abc0e5f21ca` |
| Whisper | `vocabulary.json` | `c69260f2ab26d659b7c398f9a2b2b48ed0df16c3b47d7326782fd9cba71690c1` |

### Decode commands

Model execution stays external to the repository and CI.
Set `STT_PYTHON` to the scratch Python runtime with the versions above.
Set `PARAKEET_CACHE` to its checked model directory and `WHISPER_SNAPSHOT` to its checked large-v3 snapshot directory.
Set `CORPUS_AUDIO` to the external audio root and `RUNROOT` to scratch.
Set `SERVER_REPO` to the server repository and `SERVER_SOURCE` to an empty scratch directory.
Set `IDLE_RUN` to the local idle-CPU command wrapper.

Read the pinned source into scratch:

```sh
git -C "$SERVER_REPO" archive --output="$RUNROOT/server.tar" 35b715c6dc46d8e390890caf2a0bc6bdb1b067fa
tar -xf "$RUNROOT/server.tar" -C "$SERVER_SOURCE"
export PYTHONPATH="$SERVER_SOURCE/server:$SERVER_SOURCE/client:$PWD"
```

This command runs the same decode paths and writes compatible engine outputs.
It reads engine identities from the committed data and checks the model bytes before use.
Run it from the integration repository with the settings above exported:

```sh
"$IDLE_RUN" "$STT_PYTHON" - <<'PY'
import asyncio
import hashlib
import json
import os
import wave
from pathlib import Path
import numpy as np
from faster_whisper import WhisperModel
from assist_live_server.providers.parakeet import ParakeetProvider
from tools.corpus import check_audio, load_corpus, resolve_audio

labels = load_corpus(Path("tests/data/labels.jsonl"))
root = Path(os.environ["CORPUS_AUDIO"])
assert not check_audio(labels, root)
records = load_corpus(Path("tests/data/correct_transcripts.jsonl"))
identities = list(records[0]["engine_identities"].values())
for name, identity, variable in zip(
    ("parakeet", "whisper"), identities,
    ("PARAKEET_CACHE", "WHISPER_SNAPSHOT"), strict=True,
):
    cache = Path(os.environ[variable])
    for pin in identity["model_files"]:
        with (cache / pin["file"]).open("rb") as stream:
            assert hashlib.file_digest(stream, "sha256").hexdigest() == pin["file_sha256"]
    if name == "parakeet":
        manifest = Path(os.environ["SERVER_SOURCE"]) / "assets/manifest.json"
        provider = asyncio.run(ParakeetProvider.load(cache, manifest))
    else:
        model = WhisperModel(str(cache), device="cpu", compute_type="int8",
                             cpu_threads=4, num_workers=1, local_files_only=True)
    output = Path(os.environ["RUNROOT"]) / (name + ".jsonl")
    with output.open("w") as stream:
        for label in labels:
            with wave.open(str(resolve_audio(root, label["audio_path"]))) as wav:
                pcm = wav.readframes(wav.getnframes())
            if name == "parakeet":
                text = provider._decode_final(pcm)
            else:
                audio = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / np.float32(32768)
                segments, _ = model.transcribe(
                    audio, language="en", beam_size=5, temperature=0,
                    vad_filter=False, condition_on_previous_text=False,
                )
                text = " ".join(segment.text.strip() for segment in segments)
            stream.write(json.dumps(dict(id=label["id"],
                audio_sha256=label["audio_sha256"], transcript=text,
                engine=identity)) + "\n")
PY
"$IDLE_RUN" uv run --locked python tools/correct_transcripts.py from-engines --labels tests/data/labels.jsonl --engine-a "$RUNROOT/parakeet.jsonl" --engine-b "$RUNROOT/whisper.jsonl" --data "$RUNROOT/rebuilt.jsonl"
```

### Regression tests

Before implementation, the new tests gave `7 failed` against production code at `9cf62b9`.
`PROMPT_USED_WITHOUT_CORRECT_TRANSCRIPT` found an `accuracy` result of 1 without correct transcripts.
The other failures named `TRANSCRIPT_TOOL_MISSING`.

The report tests supply correct-transcript records to their fixtures.
New tests use different prompt text to check correct-command `accuracy` and the two word-error-rate paths.
They also check the unchanged intent rule, pending rows, import validation, and stale data pins.

The explicit engine-header test gave `SHARED_ENGINE_HEADER_REJECTED` before the header implementation.
One header must be first. The schema checks reject unknown engine names on recording rows.
The review commands also reject a changed data file with an unchanged pin.

Four syntax-valid scratch mutations each gave a named assertion failure:

- Use the prompt for `accuracy`: `ACCURACY_USED_PROMPT`.
- Count a pending engine result as correct: `PENDING_COUNTED_AS_CORRECT`.
- Accept an unknown listening ID: `UNKNOWN_LISTENING_ID_ACCEPTED`.
- Accept an engine name missing from the header: `UNKNOWN_ENGINE_NAME_ACCEPTED`.

The unchanged scratch control gave `19 passed`.
Only `tools/report.py` calculated prompt-based `accuracy` results.
The replay runner's observed-transcript consistency check does not calculate `accuracy`.
The virtual text-input check keeps the prompt, and the fault runner stays unchanged in this change.
No bench change or hardware acceptance result is part of this record.

## Fault runner fallback baseline path and stop calibration

Date: 2026-11-03 (UTC).

A bench run on `59dfc0b` gave two results that the fault rule did not measure correctly.
For one recording, the two engines gave the first word "A" through the assist-live pipeline path.
The fallback engine did not give that word through `POST /api/stt`.
Thus the fallback baseline came from a different audio path than the trial.
The `speech` trials had one stop-latency sample of 0.506 s, and the margin was equal to the latency.
Then each voice window had to be 1.052 s or longer, and all ten windows were 0.342 s to 0.562 s.

The runner gets the fallback baseline from a temporary HA pipeline.
That pipeline uses the fallback STT entity, the same sender, and the same audio settings as the trial.
That path has no assist-live code between HA and the fallback engine.
Before the `speech` trials, the runner gets five stop-latency samples.
The planned stop request is the window middle minus the median latency.
The margin is half of the sample range plus 20 ms, and a window shorter than two margins gives `unavailable`.

```sh
uv run --locked pytest tests/test_fault_baselines.py tests/test_fault_calibration.py tests/test_fault_runner.py tests/test_fault_cleanup.py -q
```

On `59dfc0b`, the new tests stopped at `FALLBACK_BASELINE_USES_PIPELINE` and `CALIBRATION_SAMPLE_COUNT`.
After the change, the full test set gave 1698 correct results on HA 2026.10.4 and on HA 2026.10.1.

## Fault runner replacement test runs

Date: 2026-11-03 (UTC).

A stop not in the labelled voice window did not test a fault during voice.
The runner keeps that test run with `status: invalid_injection` and all its records.
It makes a replacement test run for the same slot and recording, with a maximum of three test runs.
Three misses give an `unavailable` slot and an unsatisfactory gate result.
Only stop timing selects a replacement, not the transcript or other acceptance fields.

The same rule applies to a labelled pause window.
The `before` and `after-final` fault points do not get replacement test runs.

Each plan uses all stop-latency samples collected before it, also samples from invalid test runs.
Each test run keeps a copy of its plan samples and its own measured stop latency.
For each fault point, the shared gate and report give five counts:
`counted_trials`, `passed`, `failed`, `unavailable`, and `invalid_attempts`.

The 17 new tests gave 17 failures with production code from `d8895e6` in an isolated copy.
The unchanged scratch control gave `17 passed` after the change.
The fault, calibration, and report tests together gave `312 passed`.

```sh
uv run --locked pytest tests/test_fault_attempts.py tests/test_fault_runner.py tests/test_fault_calibration.py tests/test_report.py -q
```

Three syntax-valid scratch mutations each gave a named assertion failure:

- Select replacements from the transcript: `OUTCOME_BLIND_REPLACEMENT`.
- Remove the test-run limit: `ATTEMPT_CAP_THREE`.
- Count an invalid test run as `failed`: `INVALID_NOT_IN_DENOMINATOR`.

No bench change or hardware acceptance result is part of this record.

## Listened transcripts and an `unintelligible` replacement

Date: 2026-11-03 (UTC).

The person import accepted 28 correct transcripts from the listening export.
Each imported text and audio hash agrees with the export.
The remaining export row contained a comment, not a transcript. Its text was not imported.
The operator could not understand the words in recording `tas-v1-a73c7d2f8a71335c7bf9`, also at 27 times its volume.
It has `status=unintelligible`, `source=person`, and null correct text.

The checker accepts this state only with a person as its source and no correct text.
The mark command refuses unknown IDs and rows without `status=needs_listening`.
The listening page exports this selection in version 2. Import also accepts version 1 text exports.

Correct-command `accuracy` and the two word-error-rate paths do not use these rows in their numerator or denominator.
JSON and Markdown reports give their recording counts for each partition. Latency measurements keep these recordings.
Pending rows continue to make `accuracy` and word error rate unavailable.

The unchanged source-selection rule reproduced all 250 initial recording IDs and `split` assignments.
The unintelligible recording is test-real position 73. The selection uses all 80 test timers.
The approved rule thus continues the held-out train-real order at position 121, with seed `4662103`.
Training-part replacements continue that same order. The tuning pool stays unchanged.

The new recording is `tas-v1-bfb8bfffb556002b48f5`.
Its WAV SHA-256 is `2669ac39a650473a7086064478dd3f0273b9c6414cfb686d2da6b7e8c7487e28`.
The private archive contains the unchanged WAV bytes, with directory mode `700` and file mode `600`.
The import kept all previous audio.

The engines used the model-file pins and settings from the earlier correct-transcript record:

- Parakeet: "Start the timer for one minute and five seconds."
- Whisper large-v3: "Start the timer for 1 minute and 5 seconds."

The token lists agree, so this row is `final` with `source=engines_agree`.
The source prompt and intent stay unchanged.
The aligner used `MMS_FA` and the initial tuning-only energy parameters, without a new calibration.

The new row keeps its boundary-difference, low-confidence, and transcript-mismatch review flags.
Its energy boundary is sample `37439`. Its aligned boundary is sample `39036`.
Manual boundary review is necessary before a freeze.

| Split | Recordings | Engine agreement | Person text | Unintelligible | Pending |
|---|---:|---:|---:|---:|---:|
| held_out | 201 | 177 | 23 | 1 | 0 |
| tuning | 50 | 45 | 5 | 0 | 0 |

The held-out set contains 200 correct transcripts. No correct transcript is missing.
The correct-transcript file pin is `018221bfa7eda0fe099cb2ac2daa4172329c25a17fbef21e0cc869dbc6aa163c`.
The 250 previous corpus records stay unchanged. The data pin changed, not the M01 freeze.

`tests/data/corpus.sha256` stays unchanged because pause supply, prefix supply, and boundary review are not complete.
The corpus check gives replay counts of 201 and 50, and five pause or prefix failures. It refuses a freeze.

Before implementation, the new tests gave six failures against `a402c6b`.
The corpus, transcript, and report tests then gave `335 passed`.
The unchanged scratch control gave `6 passed`.
Three syntax-valid scratch mutations each gave a named assertion failure:

- Count an unintelligible recording as an error: `UNINTELLIGIBLE_COUNTED_AS_ERROR`.
- Remove the report count: `UNINTELLIGIBLE_REPORT_COUNT_MISSING`.
- Select a replacement from a different session pool: `REPLACEMENT_FROM_ANOTHER_PART`.

A local page test checked the empty-export refusal, null-text status export, saved selection, and text-button state change.
No bench change or hardware acceptance result is part of this record.

## Server audio sample counts before STT fallback

Date: 2026-11-03 (UTC).

Each diagnostic turn row with STT fallback gives `server_audio_samples` and `server_audio_last_chunk_samples`.
These nonnegative integers count 16 kHz mono samples, not audio or text.
They are 0 if the server is not available at turn start. Without STT fallback, the row does not have these fields.

The integration counts correct PCM samples when it hands a chunk to the pinned client.
The client awaits each socket write before it requests the next chunk. It has no audio queue between these steps.

The last chunk can be in flight at failure.
Thus completed local writes contain between `server_audio_samples - server_audio_last_chunk_samples` and `server_audio_samples` samples.
Socket buffers and the server can have different audio positions. These counts do not prove server receipt.

The ledger keeps the count at fallback entry. Buffered audio, fallback replay, and subsequent input do not add to it.
Each turn has its own count and last-chunk bound.
The pinned client's PCM rule refuses an odd byte count. The integration refuses that chunk before it adds samples.

Before implementation, the new tests gave `3 failed, 1 passed` with production code from `44df2e3`.
The named assertions were `unavailable_server_sent_no_samples`, `only_handed_over_samples_not_bytes_or_buffer`, and `odd_pcm_is_not_a_sent_sample`.
After implementation, the unchanged scratch control gave `7 passed`.
The tests also use the pinned client with an in-flight socket write at three different chunk sizes.

```sh
uv run --locked pytest tests/test_server_audio_samples.py -q
```

Three syntax-valid production mutations in different scratch copies gave named assertion failures:

- Count bytes as samples: `only_handed_over_samples_not_bytes_or_buffer`.
- Count buffered but unsent audio: `only_handed_over_samples_not_bytes_or_buffer`.
- Keep the count across turns: `sample_count_is_per_turn`.

No client dependency, bench setting, deployment, or hardware acceptance result changed.

## Hardware fault runner mode

Date: 2026-11-03 (UTC).

The runner has an explicit `--hardware` mode for the fault trials in the design.
It connects wake and corpus PCM without a pause and keeps each HA turn WAV in a private archive.
Pipeline selection has a cancellation-safe cleanup with state read-back. Mute stays unchanged.
New debug run IDs, satellite identity, the turn sensor, and unique recording paths supply turn identity.
The archive keeps the turn ID, debug run ID, and SHA-256.

Correlation supplies the corpus offset in the turn audio, with three high-energy window checks.
The possible-send interval uses `server_audio_samples` and `server_audio_last_chunk_samples`, minus that offset.
The complete interval must fit in the labelled window, with the measured correlation differences.
Clock estimates schedule stops but do not prove their audio positions.
Each trial's no-fault baseline uses its archived turn PCM through the shared HA sender, not the source WAV.

The initial tests gave `21 failed, 2 passed, 7 errors` against the unchanged runner at `44df2e3`.
The hardware tests gave `75 passed`, and the hardware and simulated fault suites together gave `290 passed`.
The installed-HA contract test checks debug list/get responses and the satellite field.
The shared three-try limit and outcome-independent replacement rules apply to hardware mode.

Hardware cause checks use the trial's own STT fallback cause, not aggregate fallback counts.
TTS fallback is correct behavior, and the result records its cause.
The debug run must end without an error event. Simulated cause checks stay unchanged.
Before this change, the new reply tests gave `2 failed, 1 passed`.
They found an incorrect refusal of TTS fallback and an incorrect acceptance of a reply error.

```sh
uv run --locked pytest tests/test_fault_hardware.py tests/test_fault_runner.py tests/test_fault_attempts.py tests/test_fault_calibration.py tests/test_fault_baselines.py -q
```

The unchanged scratch control gave `75 passed`.
Three scratch mutations each gave a named assertion failure:

- Baseline on source PCM: `BASELINE_ON_TURN_AUDIO_NOT_SOURCE`.
- Fault interval without the correlation offset: `OFFSET_REQUIRED`.
- No pipeline selection cleanup after an error: `PIPELINE_RESTORED_ON_ERROR`.

No audio deletion, bench run, commit, or publication is part of this record.
Hardware acceptance is not a result of these fake tests.

## A stopped hardware fault run and its cleanup

Date: 2026-11-03 (UTC).

A stopped hardware fault run can keep three things active.
The first is the `pw-play` playback process.
The second is the stopped server container.
The third is the temporary pipeline with the changed satellite pipeline select.

The runner had cleanup for these three things in `finally` sections.
No test stopped the runner during a case.
The only cancellation test checked the select `restore`.

The new tests stop the run task at four points.
The first point is during the playback.
The second point is during the `injection` wait, before the server stop.
The third point is after the server stop and before the server `restore`.
The fourth point is during the baseline run.

A fifth test stops the run with a `BaseException` that is not an `Exception`, at the same point as the first test.
A sixth test stops a full `fault_runner.run()` call in hardware mode during a case.

After each stop, the tests check the same five results.
The playback process received `terminate` and `wait`.
The server fake runs again.
The temporary pipeline fake is not in the pipeline list.
The select fake shows its recorded value again.
No task of the runner is pending after the run.

The sixth test checks the outer `finally` of the runner.
That `finally` calls the server `restore()` a second time and writes the result file.
The test checks the order of the last three steps of the run.
The last three steps are the select `restore`, the pipeline delete, and the `restore` of the outer `finally`.
The test checks the number of `restore()` calls and the `restored_healthy` field.
The run ends with the cancellation, not with a different error.

The tests use the fakes of the earlier hardware tests.
They add no new Home Assistant response shape.

```sh
uv run --locked pytest tests/test_fault_hardware.py -q
```

The new tests gave `6 passed` on `3271071` without a production change.
The full test set gave `1811 passed` on HA 2026.10.4.
The full test set gave `1811 passed` on HA 2026.10.1.

Three scratch mutations each gave a named assertion failure:

- Remove `playback.terminate()`: `PLAYBACK_TERMINATED_ON_CANCEL`.
- Remove `server.restore()`: `SERVER_RUNNING_AFTER_CANCEL`.
- Remove the outer `server.restore()`: `OUTER_SERVER_RESTORE_AFTER_RUN_CLEANUP`.

The earlier tests did not find the first mutation.
33 tests found the second mutation.
Only the sixth test found the third mutation.

No live Home Assistant, playback, or container call is part of this record.
Hardware acceptance is not a result of these fake tests.

## Fallback engine startup and setup-error cleanup

Date: 2026-11-03 (UTC).

The fallback engines are not necessary for integration setup. See the [design](design.md).
The forwarding entities keep engine IDs and find the current object at each use.
HA storage keeps the last known languages for each selected fallback entity ID.
TTS also keeps its default language and string-valued default options.
A missing engine does not remove these values, also across an HA restart.

Without stored or known languages, HA cannot validate a language for that entity.
The current engine metadata replaces stored values when the engine is available again.
The server owns advertised TTS voices. Each fallback audio response supplies its format for a new check.

A turn that must use a missing fallback records `fallback_unavailable` and the applicable failure step.
STT gives empty text with an error state. TTS gives `HomeAssistantError: fallback TTS unavailable`.
One repair issue for each part names the engine.
The next engine lookup and each due maintenance health read delete that issue after recovery.

If a client refuses the new fallback marker, the cause and failure stay in local diagnostics.
The integration does not send a dependent failure event without an accepted marker.
The fault and report gates do not accept this cause as proof of a simulated server fault.

The client pin is `d314aa4f128bfdc12ccb9e6e0ff3f7d8c1a10cd3` in the four CI-checked locations.
This client accepts the new fallback marker cause. The lifecycle tests check its timing record.

A setup error after platform forwarding removes the platforms and runtime before it propagates.
The cleanup test checks the loaded component entities and a second setup through the public reload method.

The initial eight lifecycle cases gave `8 failed` against unchanged production at `3271071`.
The metadata regression first gave `STORED_STT_METADATA_LOST` before the cache implementation.
The lifecycle tests gave `12 passed` with HA 2026.10.4.

```sh
uv run --locked pytest tests/test_fallback_lifecycle.py -q
```

Three syntax-valid scratch mutations changed production modules only and gave named assertion failures:

- Keep the engine from setup: `REPLACEMENT_STT_NOT_USED` and `REPLACEMENT_TTS_NOT_USED`.
- Keep platforms after setup failure: `FORWARDED_PLATFORM_LEFT_REGISTERED`.
- Keep a recovery issue: `RECOVERY_REPAIR_NOT_DELETED`.

No bench change or live acceptance result is part of this record.
The remaining live check uses an HA restart where the Wyoming fallback starts after assist-live.
The entry must become `loaded` without a manual reload, and a server turn must succeed.

The reviewed server commit supplies client pin `d314aa4f128bfdc12ccb9e6e0ff3f7d8c1a10cd3`.
The lock update changes only the client source and its declared revision. Other dependency entries stay unchanged.

Property reads do not make missing-engine repair issues.
Maintenance makes these issues only with HA state `CoreState.running`, not during startup.
A turn that must use a missing fallback makes the issue and records `fallback_unavailable`, also during startup.
Engine recovery continues to delete the issue on the next lookup.

Before this startup change, the six new cases gave `4 failed, 2 passed` on the prepared tree.
The lifecycle set then gave `18 passed`. The isolated startup control gave `6 passed`.
A scratch mutation without the startup check gave `BOOT_MAINTENANCE_CREATED_REPAIR` for STT and TTS.

## Fallback metadata and reload repair checks

The integration does not use stored fallback metadata for a different entity ID.
It does not use malformed metadata, and setup continues.
Unknown metadata part keys do not make a stored-state repair issue. Correct STT and TTS values stay available.

`async_unload_entry` deletes fallback repair issues for the two parts before the next setup.
The next due maintenance health read makes them only if the current engine is missing.
The reload test checks the issue placeholders after a change to the fallback selections.

The first eight repository cases gave `2 failed, 6 passed` at `8d39818`.
The named failures were `IGNORED_METADATA_MARKED_STORE_INVALID` and `UNLOAD_RETAINED_OLD_FALLBACK_REPAIR`.
The lifecycle set then gave `26 passed`.

The three current server citations use `d314aa4f128bfdc12ccb9e6e0ff3f7d8c1a10cd3`.
The server source at that commit contains the privacy sentence, provider selection rules, and text-position rules.
Historical verification citations stay unchanged.

## Hardware readiness and private failure messages

Date: 2026-11-03 (UTC).

Fake-clock tests on `2c207c0` gave `17 failed, 73 deselected` before the repair.
The hardware and fault-runner tests then gave `270 passed`.
These tests check a 2 s reply, the full 6.2 s cool-down after `idle`, and the 30 s readiness limit.
They also check a mute change during the wait, the next slot after a timeout, private error messages, and cancellation cleanup.
The last state check refuses playback after a mute change during the cool-down.
A satellite that becomes busy during the cool-down must become `idle` and get one more full cool-down before playback.

Three mutations in isolated scratch copies gave named assertion failures:

- No wait: `RESPONDING_WAIT_REACHES_PLAYBACK`.
- Cool-down before the wait: `FULL_COOLDOWN_AFTER_IDLE`.
- No error message: `TRIAL_EXCEPTION_MESSAGE_RETAINED`.

Private results keep bounded `failure_messages` without a change to the `failures` format.
The `idle` timeout names `satellite_not_idle` in the row.
No live playback, HA call, or container call ran for this repair. Hardware acceptance stays `NOT RUN`.

## Hardware readiness coverage correction and restart limit

Date: 2026-11-04 (UTC).

The earlier hardware readiness record overstated coverage of the last mute check before playback.
The mute test also made the satellite busy after the cool-down. The next `ready()` poll could refuse mute without the last check.
Thus the earlier `270 passed` did not prove that the last mute check refused playback.

The corrected test keeps the satellite `idle` when mute turns on during the cool-down.
Deletion of only the last mute check in scratch gives `MUTE_CHECKED_AFTER_COOLDOWN`.
The earlier record stays unchanged.

On `f579ac8`, the new redaction and restart-limit tests gave `3 failed` before the repair.
The hardware and fault-runner tests then gave `273 passed`.
Private messages use the cleanup redaction rules before the 500-character limit.
The restart limit is three restarts: four cool-down cycles in total (the first cycle plus three).
Exhaustion gives `unavailable` with `satellite_not_idle`, without playback or a replacement test run.

No live playback, HA call, or container call ran for this correction. Hardware acceptance stays `NOT RUN`.

## Recording qualification before hardware faults

Date: 2026-11-04 (UTC).

The [design](design.md#phases-and-gates) specifies qualification before the first hardware fault.
Qualification uses the hardware turn archive and the shared no-fault baseline path for the server and fallback engines.
The two baselines must give the corpus intent and device operations before a recording is eligible.
Qualification runs before calibration. If eligibility is not sufficient, no calibration or fault starts.

The default candidate limit is two times the number of different recordings in the initial trial plan.
The simulated-mode corpus order, pause-only selection, repeated-slot order, and same-recording replacement rules stay unchanged.
The private results give candidate and eligible counts, causes, and the two baseline transcripts.
The trial counts and denominators do not include qualification plays.
The `--qualify-only` flag stops after qualification and does not prove hardware acceptance.

On `f579ac8`, the initial qualification tests gave `11 failed, 92 deselected` before the source changes.
The timing tests gave `9 failed, 3 passed`, with `IDLE_WAIT_MEASURED`.
The hardware and fault-runner tests then gave `310 passed` with fakes.
These tests check eligibility on the two engines, each cause, candidate limits, corpus order, and cancellation cleanup.
They also check `idle_wait_seconds` and `cooldown_started_utc_ns` for qualification, calibration, and trial test runs.
The previous trial-cancellation tests keep their initial stop counts and cleanup assertions.

Three syntax-valid production mutations in scratch copies gave named assertion failures:

- Accept one engine only: `QUALIFICATION_EXTENDS_IN_ORDER`.
- Count qualification plays as trials: `QUALIFICATION_NOT_TRIALS`.
- Start calibration with not sufficient eligible recordings: `NO_FAULT_WITH_INSUFFICIENT_ELIGIBLE_RECORDINGS`.

No live playback, HA call, or container call ran for this change. Hardware acceptance stays `NOT RUN`.
The remaining live measurement is the eligible count and each cause from an approved `--qualify-only` run.

## Qualification extension and NOT RUN output

Date: 2026-11-04 (UTC).

Extension candidates first come from fault points with eligible counts below their requirements.
More different recordings can be necessary for the total target after each fault point has sufficient recordings.
In that case, all pools can supply more candidates. Corpus order stays unchanged in each selected pool.
The default limit stays at two times the initial target.

On `993055e`, the new extension and console checks gave `3 failed, 131 deselected` before the source changes.
The default-stage case had an ineligible pause recording and command recordings before the next eligible pause recording.
The initial runner spent its limit on command recordings and gave an unsatisfactory result.
The repaired runner selects the eligible pause recording and uses three plays, below its limit of four.

The hardware and fault-runner tests then gave `314 passed` with fakes.
The mixed-stage test uses four qualification plays, not six. Only the pause pool supplies extension candidates in this case.
The tests also check the total target after each fault point has sufficient recordings.
Each unsatisfactory qualification prints `NOT RUN <stage>: insufficient eligible recordings (<eligible>/<needed>)` for each selected fault point.
The counts belong to that fault point.

A syntax-valid scratch mutation used the initial extension order.
The default-stage regression test gave `AssertionError: UNMET_PAUSE_STAGE_NOT_STARVED`.
No live playback, HA call, or container call ran for this repair. Hardware acceptance stays `NOT RUN`.

## Correction: commits named in the readiness and qualification records

The three records above name the commits `f579ac8` and `993055e`.
A work branch had these commits before a rebase. The `main` branch does not have them.

In `main`, commit `04dddb4` has the same code as `f579ac8`. Only `docs/design.md` is different.
In `main`, commit `b00be87` has the qualification change of `993055e`, and its parent is `6963299`.
The tests in the three records ran on the work-branch commits.

## Public qualification counts and private hardware results

Date: 2026-11-04 (UTC).

The public fault summary gives `candidates`, `eligible`, `needed`, and counts for each cause in `qualification`.
The report writes these counts to JSON, Markdown, and the fault-gate output without private recording records.
Hardware mode refuses repository output with `HARDWARE_OUTPUT_IN_REPOSITORY`, also for symlink targets and checked output.
The simulated-output and native-matrix rules stay unchanged.

On `cb93a67`, the selected tests gave `8 failed, 10 passed, 419 deselected` before the source changes.
The failures named the missing public counts, the hardware output rule, and refusal before hardware preflight.
After the repair, the related suites gave `437 passed` with this command:

```sh
uv run --locked pytest tests/test_fault_runner.py tests/test_fault_hardware.py tests/test_report.py -q
```

The full suite gave `1909 passed` with HA `2026.10.4` and HA `2026.10.1`.

Two syntax-valid production mutations in scratch copies gave named assertion failures:

- Drop the qualification counts: `QUALIFICATION_COUNTS_ONLY` (`2 failed, 178 deselected`).
- Accept hardware output in the repository: `HARDWARE_REPOSITORY_OUTPUT_REFUSED` (`4 failed, 2 passed, 144 deselected`).

The tests check external output, repository output, and an external symlink into the repository without hardware operations.
No live playback, HA call, or container call ran for this repair. Hardware acceptance stays `NOT RUN`.

## Hardware fault-runner timer removal

Date: 2026-11-04 (UTC).

The hardware runner removes satellite timers before the first play, after each captured test run, and during cleanup.
Qualification, playback calibration, and trial test runs use this rule.
Cleanup also tries removal after cancellation or an error and keeps the initial error.
A removal failure stops subsequent plays with `timer_cancel_failed` without a change to the completed test run's status.

The HA `2026.10.3` sources supply the response contract:

- `homeassistant/components/intent/timers.py:982-1001`: The cancel-all handler gives a response, also for 0 timers.
- `homeassistant/helpers/intent.py:1439-1456,1523-1555`: The response uses `action_done`. An error uses `error`.
- `homeassistant/components/intent/timers.py:338-351`: Cancellation sends a `cancelled` event to the device handler.

Before source changes on `ea9333a`, this command gave `20 failed` with synthetic fakes:

```sh
uv run --locked pytest tests/test_fault_timers.py -q
```

After the repair and seven more boundary tests, the same command gave `27 passed`.
The last tests against isolated base modules gave `27 failed`.
The tests check the native request fields, response failures, call order, cleanup, and the unchanged status of each completed test run.
A cancel sends a timer `cancelled` event. The operation record and grading do not include this event.
The actual hardware-trial collector also closes its event capture before timer removal.

Four syntax-valid source mutations in scratch copies gave named assertion failures:

- Skip removal after test runs: `CANCEL_AFTER_EACH_CAPTURE_BEFORE_NEXT_IDLE_AND_CLEANUP`.
- Send removal before operation capture: `REAL_CANCELLED_EVENT_OUTSIDE_OPERATION_CAPTURE`.
- Skip cleanup removal: `CLEANUP_CANCEL_ON_ERROR_AND_CANCELLATION`.
- Move cleanup into the selected-pipeline context: `OUTER_CANCEL_AFTER_READY_ERROR`.

Before the move to outer-run cleanup, four more cases gave failures for readiness and initial server-restoration errors.
After the move, each error path tries removal one time. The initial error keeps a note if cleanup removal gives an error.
The success path keeps one cleanup call. The related suites gave `417 passed`.

Each test command used the idle-CPU wrapper. No live playback, HA call, or container call ran.
Hardware acceptance stays `NOT RUN`.

## Test-agent timers use the virtual receiver

Date: 2026-11-04 (UTC).

The test agent gives the native agent its virtual timer device and `satellite_id=None`.
The record and the device-operation bridge keep the input device.
The command's area context comes from the virtual device's area, not the input satellite's area.
The initial satellite pipeline receives the agent reply for TTS.

The installed HA `2026.10.4` package and the `task ha-minimum` environment for HA `2026.10.1` have the same source rules:

- `components/conversation/default_agent.py:606-608,641-642` resolves the device and gives it to the intent handler.
- `components/conversation/default_agent.py:1419-1424` replaces the supplied device with the satellite's device from the entity registry when a satellite ID is available.
- `components/conversation/default_agent.py:1426-1429` gets the area from the selected device when the satellite supplies no area.
- `components/intent/timers.py:894-902` starts the timer with the intent's device ID.
- `components/intent/timers.py:310-311` sends a started callback only for timers without `conversation_command`.

On `ea9333a`, the new timer-routing tests gave `4 failed, 4 passed` before the source change.
The four satellite cases gave `AssertionError: native timer device` for usual timers and scheduled commands in the two response groups.
The virtual-device cases gave `4 passed`.
After the repair, this command gave `57 passed` in the HA test harness:

```sh
uv run --locked pytest tests/test_virtual_timer_routing.py tests/test_test_environment.py tests/test_native_functions.py -q
```

The tests use a different satellite timer handler and the actual virtual receiver callback.
They check the timer interval, operation record, input device, voice-turn connection, virtual area, and the two response groups.
Scheduled commands keep their `timer.scheduled` record without a native timer callback.
The pipeline tests send the two replies to fake TTS through the input satellite's pipeline.

Two syntax-valid agent mutations in scratch copies gave named assertion failures:

- Forward the input device: `native timer device` (`4 failed, 4 passed, 2 deselected`).
- Drop the operation record: `timer operation recorded` (`8 failed, 2 deselected`).

No live HA call, playback, or container operation ran for this repair. Hardware acceptance stays `NOT RUN`.

## Test-agent turn connections and fault-runner causes

Date: 2026-11-04 (UTC).

The agent finds the latency sensor through the loaded entry's satellite mapping and the sensor's unique ID.
The input device stays in the record. Voice type, freshness, and one-claim checks stay unchanged.
The HA harness uses two satellites on one entry and different sensor devices with shared MAC connections.
It checks each satellite's own turn, stale turns, claimed turns, missing mappings, entries that are not loaded, and ambiguous mappings.

HA `2026.10.1` and `2026.10.4` have the same public source interfaces:

- `config_entries.py:2325-2333` supplies loaded entries.
- `helpers/entity_registry.py:2688-2693` supplies an entry's entities.
- `helpers/device_registry.py:2049-2056` gives the rules for connections shared across config entries.
- `components/intent/timers.py:988-1001` sets `speech_slots.canceled`, also for `0` timers.
- `helpers/intent.py:1518-1536` serializes `speech_slots`.

On base `3ee6251`, the new tests gave `14 failed, 186 passed` before the source change:

```sh
uv run --locked pytest tests/test_agent_turn_link.py tests/test_fault_timers.py tests/test_fault_hardware.py -q
```

The failures named missing turn connections, missing cancel counts, correlation causes, and baseline intents that did not agree with the corpus.
The initial repaired suites, with native-function and virtual-timer tests, gave `215 passed`.
More boundary tests distinguish engine failures without a transcript from incorrect intent results.
The runner tests check that a missing live connection stops qualification, calibration, and fault plays.
Cancel counts stay in the private result for each call. A missing count stays `null`.

Three syntax-valid source mutations in scratch copies gave named assertion failures:

- Look up sensors on the input device: `ENTRY_MAPPING_OWN_FRESH_UNCLAIMED_TURN`.
- Select the first sensor of the entry without the satellite-key check: `ENTRY_MAPPING_OWN_FRESH_UNCLAIMED_TURN`.
- Change a correlation failure to `unavailable`: `CORRELATION_REJECTION_NAMED`.

The test commands used the idle-CPU wrapper. No live HA call, playback, or container operation ran.
Hardware acceptance stays `NOT RUN`.

## Hardware correlation replacements and stop margin

Date: 2026-11-04 (UTC).

Calculated hardware correlation with `complete != True` gives an invalid test run with `correlation_unavailable`.
The runner replaces it without the transcript or acceptance result, with a maximum of three test runs for each slot.
A missing correlation row stays unavailable without replacement. Qualification causes stay unchanged.
Simulated and hardware plans use half the inclusive interquartile range of all stop samples, plus 20 ms.
The median latency and measured-stop window checks stay unchanged.

Before the source change, the calibration and hardware suites gave `18 failed, 182 passed` on base `a577344`.
The repaired calibration, hardware, replacement, runner, and timer suites gave `446 passed`:

```sh
uv run --locked pytest tests/test_fault_calibration.py tests/test_fault_hardware.py tests/test_fault_attempts.py tests/test_fault_runner.py tests/test_fault_timers.py -q --tb=short
```

The tests include all four fault points, correct and incorrect transcripts, replacement recovery, exhaustion, complete correlation, and invalid measured stops.
Twelve driver tests first found an overwritten correlation cause. The repaired driver keeps `correlation_unavailable` for peak, ratio, and window-agreement failures.

The first 15 stop samples from the run give `M = 0.070105081` seconds. The 340 ms test window is available.
The calibration assertion changes from `0.04` to `0.025` seconds for five samples.
The subsequent-attempt assertion changes from `0.12` to `0.07` seconds for two samples.
The two assertions check the margin from all available samples, with the new interquartile rule.

Three source mutations in scratch copies gave named assertion failures:

- Use the full-range margin: `RUN_MARGIN_INCLUSIVE_IQR` (`1 failed`).
- Give correlation failures unavailable status without replacement: `HARDWARE_ATTEMPT_CAP_THREE` (`4 failed, 16 passed`).
- Remove the 20 ms term: `MARGIN_FIXED_20MS` (`4 failed`).

An isolated copy of base `a577344` with the current tests gave `32 failed, 188 passed`.
This includes the two changed calibration expectations. The complete-correlation grading checks were satisfactory on that base.
All test commands used the idle-CPU wrapper. No service, live HA call, playback, or container operation started.
Hardware acceptance stays `NOT RUN`.

## Hardware fault failure names

Date: 2026-11-06 (UTC).

Simulated and hardware trials use one helper for default failure codes and messages.
An unavailable hardware baseline gives `BASELINE_UNAVAILABLE` when the row has no other named cause.
A transcript or operations mismatch without a named cause gives `INCORRECT_TRANSCRIPT_OR_OPERATIONS`.
The messages keep these two codes. They do not use the generic message or a token marker.

Previous hardware causes and the simulated baseline code stay unchanged.
Status, acceptance, replacement, and trial counts stay unchanged.

Before the repair, the hardware regression gave `2 failed, 3 passed`.
The failures named the missing transcript-mismatch and baseline codes.
After the repair, the fault suites gave `484 passed`:

```sh
uv run --locked pytest tests/test_fault_hardware.py tests/test_fault_runner.py tests/test_fault_attempts.py tests/test_fault_baselines.py tests/test_fault_calibration.py tests/test_fault_cleanup.py tests/test_fault_timers.py -q
```

The tests also check previous correlation, invalid-injection, and turn-link causes, with status and count assertions.
A scratch mutation removed the shared helper from the hardware result path.
The named test `test_hardware_run_names_failure_without_changing_existing_causes` gave `2 failed, 3 passed`.
The two failures used the assertion `HARDWARE_FAILURE_NAMES_EXACT_CAUSE`.

`task check` and `task ha-minimum` each gave `2028 passed`, with exit code 0.
Ruff, mypy, the append-only check, and the privacy checks were satisfactory.
All commands used the idle-CPU wrapper. Hardware acceptance stays `NOT RUN`.

## Hardware reason-field failure names

Date: 2026-11-06 (UTC).

The first failure-name tests put correlation and invalid-injection causes in `failures`.
Production keeps these causes in `hardware_invalid_reason`, with `failures` empty.
The shared helper checks `failures`, `hardware_invalid_reason`, and `unavailable_reason` before it adds a default code.
Previous cause fields, messages, console lines, and exhausted-slot rows keep their previous causes.
Acceptance, status, replacement, and count rules stay unchanged.

Before this repair, the corrected hardware regression gave `5 failed, 4 passed`.
The four invalid-injection causes and the unavailable cause found the incorrect default codes.
After the repair, the same regression gave `9 passed`.
The tests check console lines and the replacement row after `MAX_SLOT_ATTEMPTS`, through the production run loop.
The preservation tests use `PLAYBACK_FAILED` in `failures`, not an invented turn-link code.

A scratch mutation that removed the cause-field checks gave `5 failed, 4 passed` in the named regression.
`task check` and `task ha-minimum` each gave `2031 passed`, with exit code 0.
Hardware acceptance stays `NOT RUN`.

## STT hints after a device rename

Date: 2026-11-21 (UTC).

A device rename changes the names of the entities on that device, but HA sends no entity registry event for it.
Before this repair, the hints kept the previous device name until a different registry change or a restart.
The hint service also listens to device registry updates that change `name`, `name_by_user`, or `area_id`.
These updates use the same 5 s debounce timer, and the listener stops when the hint service stops.

Before this repair, the new tests in `tests/test_stt_hints.py` gave `4 failed, 1 passed` on HA 2026.10.4 and on HA 2026.11.2.
The failures used the assertions `device_rename_one_send_per_satellite` (two cases), `device_area_change_one_send_per_satellite`, and `stop_removes_device_listener`.
The one satisfactory test checks that a `sw_version` update starts no send.
After the repair, `tests/test_stt_hints.py` gave `23 passed` on HA 2026.10.4 and on HA 2026.11.2.

A scratch mutation removed `name_by_user` from the device filter.
The test `test_device_rename_refreshes_hints[name_by_user]` gave `1 failed, 4 passed` with the assertion `device_rename_one_send_per_satellite`.
`task check` and `task ha-minimum` were not run for this change.

When HA changes a device into a child device, the update event contains `parent_device_id` but no name or area field.
After the conversion, the entity names start with the parent device name.
The default agent also listens to `parent_device_id`, so the hint service also listens to it.
The test `test_device_child_conversion_refreshes_hints` changes a device with an Assist entity into a child device. Then it checks that the hints contain the new full name.

Before this repair, `tests/test_stt_hints.py` gave `1 failed, 23 passed` on HA 2026.10.4 and on HA 2026.11.2, with the assertion `device_conversion_one_send_per_satellite`.
After the repair, it gave `24 passed` on the two versions.
A scratch mutation that removed `parent_device_id` from the device filter gave the same failure on HA 2026.10.4.

## HA 2026.11.2 compatibility

Date: 2026-11-21 (UTC).

The first HA `2026.11.2` run gave `1 failed, 2030 passed`.
The test called `async_get_chat_session` without the new `context` argument.
The test checks the helper signature and supplies `context=None` when the helper accepts it.
The locked development environment stays on HA `2026.10.4`.

The HA `2026.11.2` target uses Python `3.14.2` and test plugin `0.13.375`.
It installs HA through a dependency override in an isolated virtual environment.
It uses `home-assistant-intents==2026.10.27` and keeps the other component pins.
The pytest bootstrap installs the HA HTTP client alias before test plugin `0.13.375` imports `respx`.
It supplies the logger helper at the import path that test plugin `0.13.375` uses.
Remove this adapter when a new test plugin release uses the HA helper import paths.

The new native-pipeline test uses the assist-live STT entity and ledger.
It checks the last transcript, voice turn, timing event, and HA internal STT dispatch.
A scratch mutation that removed the `stt_final_received` timing mark gave `1 failed` in this test.
The CI tests first gave `3 failed` for the missing version, target, and result requirement.
A scratch mutation that omitted the new result requirement also gave `1 failed`.
The two scratch mutations gave exit code 0 for the Python syntax check before the tests ran.

Commands and results:

```text
task check
2041 passed in 119.27s (0:01:59)
PASS integration bootstrap
PASS CI
PASS public data matches=0
task ha-minimum
2041 passed in 125.44s (0:02:05)
task ha-2026-11
2041 passed in 123.52s (0:02:03)
```

The three commands used the idle-CPU wrapper and gave exit code 0.
No integration runtime code, device, or household service changed.
Hardware acceptance stays `NOT RUN`.

## Streaming WAV conversion

Date: 2026-11-21 (UTC).

The test `test_ha_tts_stream_conversion_keeps_streaming_wav_pcm` uses the assist-live TTS entity with HA.
It sends text through `ResultStream.async_set_message_stream` and reads audio with `ResultStream.async_stream_result`.
It uses `tts.async_create_stream`, the public API that the Assist pipeline uses.
The test records converter calls without replacing the converter result.
Sample options make HA use conversion for WAV input and WAV output.

The test checks WAV, `getframerate()==16000`, `getnchannels()==1`, `getsampwidth()==2`, and PCM format.
The decoded PCM must equal all 3884 bytes from the synthetic server chunks and the entity output.
The test also checks for audio after the last sample.
HA `2026.11.2` does not use FFmpeg for compatible-WAV input.
HA `2026.10.1` and `2026.10.4` use FFmpeg through the same public API.

The scratch mutation `streaming_wav_declares_four_data_bytes` changes the WAV `data` size from `0xFFFFFFFF` to `4`.
Its Python syntax check gave exit code 0.
HA's FFmpeg conversion gave exit code 0 with only four PCM bytes.
The new test gave `1 failed in 0.26s` at `HA_STREAM_PCM_CHANGED`.

Test results:

| HA version | Result |
|---|---|
| `2026.10.1` | `1 passed in 0.32s` |
| `2026.10.4` | `1 passed in 1.68s` |
| `2026.11.2` | `1 passed in 0.87s` |

The tests used the idle-CPU wrapper. No production code changed.
Hardware acceptance stays `NOT RUN`.

## FFmpeg prerequisite for WAV tests

Date: 2026-11-21 (UTC).

CI installs FFmpeg before pytest in `unit` and `ha`.
They run `apt-get update`, then `apt-get install --yes --no-install-recommends ffmpeg`.
They print the version with `ffmpeg -version | head -1`.
The CI checker checks the install command and its position before pytest.
Before this guard, the new tests gave `8 failed in 1.40s`.
After the guard, the CI and conversion tests gave `79 passed in 16.06s`.

The local test checks for `ffmpeg` on `PATH` without an install command or skip.
With no binary on `PATH`, it gave `1 failed in 0.30s` at `FFMPEG_REQUIRED_FOR_HA_TTS_CONVERSION`.
No local packages changed.

The WAV test checks mono output and stereo output.
For HA `2026.11.2`, it checks no FFmpeg subprocess for mono and one FFmpeg subprocess with raw-PCM input for stereo.
The CI tests use `ffmpeg_install()` without the previous setup loop.
Stereo PCM follows FFmpeg's `-3 dB` pan law, with equal outputs and a `1 LSB` tolerance.

The conversion tests give `2 passed` on each of HA `2026.10.1`, `2026.10.4`, and `2026.11.2`. The CI tests give `78 passed`.
A scratch change that writes the stereo WAV without FFmpeg gives a failure at `HA_WAV_FFMPEG_NOT_USED`.

## Health deadlines in integration tests

Date: 2026-11-21 (UTC).

A 250 ms health response reproduced the local-only selection test failure without host load.
The test selected local fallback, not the server transcript, and recorded `health_timeout`.
The same response gives `PASS` with an explicit test-only health limit.

The production health limit stays at 200 ms in one `HEALTH_TIMEOUT` constant.
Tests for policy, content, and order use explicit fixtures for unrelated health, message, and I/O deadlines.
The health-timeout cases keep the production limit and a server response after 250 ms.
The controlled-clock deadline tests keep their boundary values and assertions.

The changed test files and the STT and TTS deadline files give `423 passed` in isolated runs.
A scratch mutation that changes the production health limit to 10 s gives a failure in the real-client health-timeout test.
It records `stream_closed`, not the necessary `health_timeout`.
No production timing value changes.

## Published client pre-release pin

Date: 2026-11-22 (UTC).

The manifest, development environment, Taskfile, and CI use the published PyPI pre-release `assist-live-client==0.1.0a1`.
`uv lock` changed only the client requirement metadata and client package record.
No HA or test package changed in the lock.

The first guard tests gave `2 failed`: CI accepted a different manifest pin, and the package guard accepted a Git client source.
One more test gave `1 failed` because CI accepted `0.0.0` in the release command.
The corrected guards give named failures for stale project, lock, task, CI, and release-workflow pins.
They also refuse a client source override.

The guard and public-tree test set then gave `163 passed`.
The local package check and `check_release_pin.py --pypi-version 0.1.0a1 --require-published` gave `PASS`.
The formatter, linter, workflow check, and type check also gave `PASS`.

The checked server revisions are `d314aa4` and `f3c1341`.
Only the package version changed, from `0.0.0` to `0.1.0a1`.
The four Python source files have the same bytes at these revisions and in the installed PyPI wheel.
Public functions, signatures, model fields, `ProtocolError`, `ConversationIdError`, `STAGE_OWNERS`, and protocol constants did not change.
The client dependency stays at `aiohttp>=3.14.4,<4`.
Its Python minimum stays at `>=3.14.2`.

The installed client dependency versions are:

| Package | HA 2026.10.1 | HA 2026.10.4 | HA 2026.11.2 |
|---|---|---|---|
| `assist-live-client` | `0.1.0a1` | `0.1.0a1` | `0.1.0a1` |
| `aiohttp` | `3.14.4` | `3.14.5` | `3.14.5` |
| `aiohappyeyeballs` | `2.7.1` | `2.7.1` | `2.7.1` |
| `aiosignal` | `1.4.0` | `1.4.0` | `1.4.0` |
| `attrs` | `26.1.0` | `26.1.0` | `26.1.0` |
| `frozenlist` | `1.8.0` | `1.8.0` | `1.8.0` |
| `idna` | `3.20` | `3.20` | `3.20` |
| `multidict` | `6.9.1` | `7.2.0` | `7.2.1` |
| `propcache` | `0.5.4` | `0.5.4` | `0.5.4` |
| `yarl` | `1.25.1` | `1.25.1` | `1.25.1` |

These results use the pinned HA and test-plugin versions, with `tests/ha-2026-11-override.txt` for HA 2026.11.2.
They do not prove live hardware acceptance.

## Fallback transcripts and tool checks

Date: 2026-11-22 (UTC).

The measurement table gives the integration ownership of `stt_final` when HA uses its STT fallback.
The ledger sends this event to the server after the `fallback_used` event for `stt`.
The fallback supplies `data.transcript` only when the turn requests transcript storage.
The permission comes from the turn-open request, not a subsequent option change.
The server must also let the turn store transcripts.
The replay tool reads this field from the exported `stt_final` event.

The fallback tests first gave `2 failed, 34 passed` because the transcript field was missing.
After the repair, they gave `36 passed`.
A scratch mutation removed the permission check and gave `2 failed, 34 passed`.
The two failures identified transcript disclosure on turns without permission.

The release workflow check refuses a null, list, or string `env` value with `release pin environment`.
These tests first gave `3 failed, 85 passed` with `AttributeError`.
After the repair, the CI tests gave `88 passed`.
A scratch mutation removed the guard and reproduced all three failures.
The release-pin and CI tools share the client-version pattern from `check_release_pin.py`.
No new module is necessary.

The archive test runs the workflow's archive, extraction, and package-check commands locally without publication.
The first run gave `release_archive_packaging_failed` and `['manifest requirements']` because `uv.lock` was missing.
The archive includes `uv.lock` and keeps the client-pin check.
The package tests then gave `2 passed`.
A scratch mutation omitted `uv.lock` and reproduced the named failure.

The P1 device `ProfileSelector` is unavailable, as `docs/testing/device-replay.md` states.
P1 cannot run without an adapter that applies `safe` and `fast` and checks the selected device setting.
The documentation gives no adapter selection for a CLI selector.
The selector code did not change.

### Hint length sample on HA 2026.11.2

A synthetic sample used 12 device names with four entity names each in the HA registries.
The HA alias helper supplied each complete name with its device prefix.
Five of the 48 names had more than 64 characters, and the hint builder kept 43 names.
One of 40 names was longer than the limit in the group with ten ordinary device names.
Four of eight names were longer than the limit in the group with two deliberately long device names.
The five long names had 67, 68, 70, 85, and 88 characters.

This purpose-selected sample is not a measurement of name frequency in installations.
Keep the server limit unchanged, and continue to reject long names.
Use a short explicit Assist alias when a complete name is longer than the limit.
Truncation can change a device name or make two names the same.

### Complete check results

The serialized checks gave these results:

| Command | Result |
|---|---|
| `task check` with the private denylist | Exit 0, `2072 passed in 72.03s` |
| `task ha-minimum` | Exit 0, `2072 passed in 71.11s` |
| `task ha-2026-11` | Exit 0, `2072 passed in 418.88s` |

Each command used the idle-CPU wrapper and a 40-minute limit.
The main check included the formatter, linter, workflow check, type check, bootstrap, CI, append-only record check, and public-data checks.
The type check found no issues in 37 source files.
Gitleaks found no leaks, and the public-data check gave `matches=0`.
The local package check and the script-mode CI check also gave `PASS`.
These checks do not prove hardware acceptance or supply the missing P1 adapter.

## Pipeline probe connection checks

The probe refuses WebSocket redirects and sends credentials only to the checked address.
The tests use loopback servers with ports that the operating system selects.
They check two redirect cases: a different path on the same server and a path on a different server.
In each case, the probe refuses the redirect before it connects to the second address.
The tests also check that the probe authenticates when the server does not redirect the connection.

## Shared connection checks for test tools

The test tools use the same redirect check for WebSocket connections and HTTP requests that send credentials to the test instance.
The fault runner accepts only sessions that have this check.
The tests include the fault runner, the test environment, and the device recorder.

## HA quality scale: Bronze rules

The integration has a quality scale file at `custom_components/assist_live/quality_scale.yaml`.
The file has the 54 rules: 19 `done`, 30 `todo`, and 5 `exempt`.
Three Bronze rules stay `todo`: `brands`, `config-flow-test-coverage`, and `test-before-setup`.
Thus the integration does not have the Bronze tier.

| Change | Before the change | After the change |
|---|---|---|
| Runtime data in `ConfigEntry.runtime_data` | `AttributeError` on `entry.runtime_data` | Satisfactory test |
| Abort for the same server URL and token | The flow did not abort | Satisfactory test |
| Entity names in the context of the device | `has_entity_name` was `False` | Satisfactory test |

The entity IDs in the registry do not change. The displayed names change:

| Entity | Before | After |
|---|---|---|
| STT | `assist-live <key>` | `<device name> assist-live STT` |
| TTS | `assist-live <key>` | `<device name> assist-live TTS` |
| Latency sensor | `assist-live <key> last turn latency` | `<device name> assist-live last turn latency` |

The local hassfest image (`ghcr.io/home-assistant/hassfest:latest`, image `e5d933ccc7c5`) accepted the file.
It also accepted three bad copies: a file without one rule, the manifest value `custom`, and the manifest value `bronze` with `todo` rules.
Thus hassfest does not examine the file for a custom integration.
`tests/test_quality_scale.py` examines the rule list, the status values, and the comments.
The manifest has no `quality_scale` key, because hassfest ignores it and no local HACS image can examine it.

The branch coverage of `config_flow.py` is 91 %.
No test completes a flow to a new entry.

| Command | Result |
|---|---|
| `task check` without the private denylist | Exit 0, `2076 passed in 71.06s` |
| `task ha-minimum` | Exit 0, `2076 passed in 71.36s` |
| `task ha-2026-11` | Exit 0, `2076 passed in 156.74s` |
| hassfest with the local image | Exit 0, `Invalid integrations: 0` |

The type check found no issues in 38 source files.
Gitleaks found no leaks, and the public-data check gave `matches=0`.
The private denylist check did not run.

### Correction: config flow coverage and stored server URL

The section "HA quality scale: Bronze rules" states that no test completes a flow to a new entry.
That statement is not correct at this time.
`test_second_open_flow_aborts_after_first_creates_entry` and `test_stored_url_gives_the_validated_request` complete a flow to a new entry.
The 91 % branch coverage of `config_flow.py` is from a measurement before these tests.
The coverage is not measured again, and `config-flow-test-coverage` stays `todo`.

A new entry keeps the server URL that the flow validated, without a trailing "/".
The pinned client makes the same change.
The duplicate check compares the bindings request that the client makes from each URL.

## Reply start before the first server audio

The tests use a server that sends its audio format and waits for a signal before it sends audio.
The 22050 Hz stream can give a WAV header and 11026 bytes of silent PCM before that signal.
The 16000 Hz stream waits for server audio. A fast 22050 Hz stream adds no silent PCM.

The tests also examine fallback before and after the stream gives silent PCM.
They examine cleanup when HA closes the stream or cancels a read.

If a stream for a reply with only spaces or tabs ends without server audio, it gives only silent PCM.
Diagnostics count the start, not a failure or a fallback.

Diagnostics show the server format and the audio output type in different fields.
The tests examine the output type when the server refuses the reply after it gives the format.
They also examine the output type when the fallback adds PCM in the same stream.

The public HA TTS stream test uses WAV on all tested versions.
The FLAC test uses the satellite format (48 kHz mono) on HA 2026.11.2.
HA 2026.10.1 and 2026.10.4 do not run this FLAC test because their converter reads WAV input.

With the HA 2026.10.4 converter command and FFmpeg 9.1, the test input was a WAV header and silent PCM at 22050 Hz.
For 250 ms, 500 ms, and 1000 ms of silent PCM, FFmpeg gave no FLAC bytes in 2 s with the input pipe open.
When the pipe closed, FFmpeg gave 8295, 8334, and 8399 bytes for those inputs.
The satellite and a live HA installation are not part of these tests.

| Check | Result |
|---|---|
| TTS tests on the base commit | The slow-server test timed out. The refusal tests gave the incorrect value `streamed`. |
| TTS tests with the change | `16 passed, 1 skipped` |
| TTS test without the deadline exit | `test_slow_22050_server_returns_before_first_audio` timed out. |
| `task check` with the private denylist | Exit 0, `2129 passed, 1 skipped` |
| `task ha-minimum` | Exit 0, `2129 passed, 1 skipped` |
| `task ha-2026-11` | Exit 0, `2130 passed` |

## Correction: quality-scale counts and checks after review (2026-11-25 UTC)

The quality-scale record for the custom integration gave 19 `done`, 30 `todo`, and 5 `exempt` rules.
After the review, `dependency-transparency` is `todo`, because no Git tag agrees with the client release.
At this time, the file has 18 `done`, 31 `todo`, and 5 `exempt` rules.
Four Bronze rules are `todo`: `brands`, `test-before-setup`, `config-flow-test-coverage`, and `dependency-transparency`.
Thus the integration is not at the Bronze level.

The duplicate check of the config flow compares only a URL that the client accepts.
A URL with a query, a fragment, user information, or a scheme other than `http` and `https` gives `invalid_url`, not `already_configured`.

## Reply start before slow server audio on a satellite (2026-11-25 UTC)

This check used one Voice PE with the stock 2 s reply timer, HA 2026.11.2, and the integration at `cb16447`.
The TTS server provider gave its first audio more than 2 s after the reply request.
In one reply turn, the device log showed these times after the reply URL:

| Step | Time after the reply URL |
|---|---|
| HTTP response of the reply starts | 1.074 s |
| Media player reports `ANNOUNCING` | 1.107 s |
| First server audio at the server | about 3.0 s |
| Announcement ends and the turn goes to the `idle` state | 6.908 s |

The turn stayed in the reply state until the announcement ended.
Before this change, each slow reply turn of this satellite went to the `idle` state 2.0 s after the reply started. The reply then played as an unrelated announcement.
The other reply turns of this check came from the HA TTS cache, so they did not use the slow path.
This check does not test question replies.

## Duplicate check of refused server URLs (2026-11-25 UTC)

| Check | Result |
|---|---|
| New tests with the config flow of `cb16447` | `6 failed`. The flow aborts with `already_configured` for a URL with a query or fragment. |
| `tests/test_config_flow.py` with the change | `61 passed` |

## Client pin to `0.1.0a2` (2026-11-25 UTC)

The manifest, development environment, Taskfile, and workflows use the published PyPI pre-release `assist-live-client==0.1.0a2`.
The lock changes only the client requirement and package entry.
The client release comes from server revision `477a594`.
The installed `client.py` and the file at that revision have the same bytes.
The client refuses HTTP redirects and WebSocket redirects, also when the WebSocket scheme, host, and port do not change.

The first `task check` gave `1 failed, 2140 passed, 1 skipped`.
The test supplied a session without `session.connector`. The client gave `AttributeError` before the WebSocket handshake.
The corrected test uses a loopback WebSocket server.

The integration does not compare the messages `redirect refused` and `session closed`.
The integration uses `ProtocolError.kind` to select the `FallbackReason`.
A redirect refusal at the WebSocket handshake gives `stream_refused`.
A closed connector gives `stream_closed`.
The shared HA session stays open after redirect refusal and after the client closes.

| Check | Result for the pin change |
|---|---|
| Published pin check | Exit 0, `PASS release pin` |
| `task check` | Exit 0, `2141 passed, 1 skipped` |
| `task ha-minimum` | Exit 0, `2141 passed, 1 skipped` |
| `task ha-2026-11` | Exit 0, `2142 passed` |

## Runtime reload, satellite entities, and TTS continuation (2026-11-26 UTC)

The reload test prevents writes to the turn store during a change of the fallback engine.
The entity test checks the devices and names for two satellites.
It checks that the entity IDs in the registry do not change.
The TTS test checks that fallback starts at the last sentence marker and speaks all the text after it.
The integration does not wait for a marker before it sends server audio.

| Check | Result |
|---|---|
| New tests on `f44516c` | `2 failed, 2 passed`. The two TTS tests gave satisfactory results. |
| Tests for runtime reload, configuration, sensors, and TTS fallback | `114 passed` |
| Three test mutations | `4 failed`. Each mutation gave an unsatisfactory result. |
| `task check` | Exit 0, `2147 passed, 1 skipped` |
| `task ha-minimum` | Exit 0, `2147 passed, 1 skipped` |
| `task ha-2026-11` | Exit 0, `2148 passed` |
| STE check | Exit 0 |
| `uv run --locked python tools/check_records.py` | Exit 0 |
| `git diff --check` | Exit 0 |

### Review checks on `b4960bd`

The test writes a new cursor after a turn store fault and checks the cursor after a second reload.
The device test starts with registry rows from the previous version.
It checks that setup removes the empty devices and keeps the satellite device, its entity, and all six assist-live entity IDs.

| Check | Result |
|---|---|
| New tests on `b4960bd` | `2 failed, 2 passed`. The device tests gave the two failures. |
| Tests for runtime reload and configuration | `65 passed` |
| Two test mutations | `2 failed, 2 passed`. Each mutation gave an unsatisfactory result. |
| `task check` | Exit 0, `2149 passed, 1 skipped` |
| `task ha-minimum` | Exit 0, `2149 passed, 1 skipped` |
| `task ha-2026-11` | Exit 0, `2150 passed` |
| STE, `tools/check_records.py`, and `git diff --check` | Exit 0 |

## Replay and fault acceptance checks (2026-11-26 UTC)

The tests use synthetic records. They do not run a satellite or a live HA instance.
There is no earlier accepted P0 or P1 result.

- The P0 test removes the bridge record from one trial. The completeness rate stays satisfactory, but `evidence_records` is unsatisfactory.
- The replay tests remove an internal event, add a duplicate, or change its owner. The report does not count the row as complete. Replay does not use `stt_final` from a different owner.
- The fault tests remove hardware scope or qualification. The hardware gate is unsatisfactory and gives the cause.
- In the stop tests, the server stops at or after `run-end`. The try is invalid. The runner does not request a stop if the first poll shows `run-end`.
- The timer test checks the virtual device ID. After a recorded timer start, a cancellation count of `0` gives `timer_cancel_failed`.
- The corpus test supplies two different pause windows for the same recording. The check does not write a freeze manifest.

| Check | Result |
|---|---|
| New tests with the tools from `93a7954` | `19 failed` |
| Corpus, replay, report, and fault test suites | `1004 passed` |
| Six test mutations | `1 failed` for each mutation |
| `task check` | Exit 0, `2182 passed, 1 skipped` |
| `task ha-minimum` | Exit 0, `2182 passed, 1 skipped` |
| `task ha-2026-11` | Exit 0, `2183 passed` |
| STE, `tools/check_records.py`, and `git diff --check` | Exit 0 |

### Review checks on `0570148`

The reply stop check replaces the previous `run-end` limit.
The runner can request a stop after `run-end` if device reply playback continues.
The stop must end before the reply ends. The check uses the server reply event if it can read that event.

The replay tests include a cache hit, server TTS, and a TTS fallback.
They check the STT and TTS handovers and reject events from the previous owner after the handover.
The timer test distinguishes active, expired, and different-device timer records.
The hardware gate test uses a synthetic intent with no operations. An HA pipeline error continues to give an unsatisfactory result.

| Check | Result |
|---|---|
| New tests with the tools from `0570148` | `6 failed, 1 passed` |
| Replay and fault test suites | `731 passed` |
| Two test mutations | `1 failed` for each mutation |
| `task check` | Exit 0, `2188 passed, 1 skipped` |
| `task ha-minimum` | Exit 0, `2188 passed, 1 skipped` |
| `task ha-2026-11` | Exit 0, `2189 passed` |

### Server turn read checks on `d4aaf21`

If the runner cannot read the server turn, the try is invalid and gives `server_read_failed`.
The tests also include no server settings and a correct record with no reply end.
If the server records the reply end, the stop request must come before it.

| Check | Result |
|---|---|
| New tests with the tools from `d4aaf21` | `4 failed` |
| Replay and fault test suites | `738 passed` |
| One test mutation | `1 failed` |
| `task check` | Exit 0, `2195 passed, 1 skipped` |
| `task ha-minimum` | Exit 0, `2195 passed, 1 skipped` |
| `task ha-2026-11` | Exit 0, `2196 passed` |

## Release, `annotate_corpus`, and turn retry checks

The release task waits for the `check_release_pin` check in the same workflow run.
`ASSIST_LIVE_RELEASES_APPROVED` controls the release.
The bootstrap check accepts the version from the release proposal and rejects a version mismatch.
The proposal changes the version in the HA manifest, not in `pyproject.toml`.

The [manual boundary procedure](testing/corpus.md#manual-boundary-procedure) keeps the audio page external to Git.
The import refuses an older review of a changed row. If you run the same import again, it makes no change.

Maintenance drops an older pending turn open with `stale_turn_open`.
It retries the latest turn open. The follow-up uses the turn that completed playback.

| Check | Result |
|---|---|
| Five regression tests on the initial code | `5 failed` |
| The same five tests with the corrections | `5 passed` |
| Scratch mutations, one for each test | `5 failed` |
| `task check` | Exit 0, `2200 passed, 1 skipped` |
| `task ha-minimum` | Exit 0, `2200 passed, 1 skipped` |
| `task ha-2026-11` | Exit 0, `2201 passed` |

### Default branch and counter checks

The archive task runs only for the default branch.
The release task does not run if the archive task does not run.
The branch check rejects a condition that lets a tag with the same name start the archive task.
The [timing design](design.md#background-timing-events) gives the counts for removed opens and events.

| Check | Result |
|---|---|
| Branch check on `09a8503` | Exit 1, `1 failed` |
| CI, corpus, ledger, and public tree tests | Exit 0, `216 passed` |
| Branch check with a short ref name | Exit 1, `1 failed` |
| `task check` | Exit 0, `2205 passed, 1 skipped` |

## Landing of the release, `annotate_corpus`, and turn retry checks (2026-11-27 UTC)

The record above has no date. Its checks ran on 2026-11-26 and 2026-11-27 UTC.
The landing gates for commit `82ab94f` gave these results:

| Check | Result |
|---|---|
| `task check` | Exit 0, `2205 passed, 1 skipped` |
| `task ha-minimum` | Exit 0, `2205 passed, 1 skipped` |
| `task ha-2026-11` | Exit 0, `2206 passed` |

The changelog and the [virtual intents procedure](testing/virtual-intents.md#device-operation-bridge) give the entity names and the sensor lookup after the change to satellite devices.

## STT and TTS failure checks (2026-11-27 UTC)

A refused recovery open lets the server check queued events. It cannot connect a live turn or make a parent turn.
After a health check error, the next hint send uses the new names.
An audio source close error or timeout does not replace a complete STT result.
If a new turn starts during an STT request, HA does not get command text from that request.

TTS reports a failure if there is a fallback error during audio output.
A text source error is not the end of complete text.
After a TTS failure, each new text part starts a new 2 s wait. The failure event contains the text that the entity received.
The continuation point stays at the last complete sentence marker.
A new health response with the same voice list clears a repair for a voice on that list.

| Check | Result |
|---|---|
| Regression cases on `6b7aae3` | 14 test failures |
| Regression cases with the corrections | `14 passed` |
| Scratch mutations | One test failure for each of the eight mutations |
| Active text after TTS failure on the first reviewed version of this change | 2 test failures |
| Active text with the new wait | `2 passed` |
| Total text wait mutation | 2 test failures |
| Active text with a 300 ms event loop pause and a test clock | `2 passed` |
| Text stalls at the test clock deadline | `2 passed` |
| `task check` | Exit 0, `2221 passed, 1 skipped` |
| `task ha-minimum` | Exit 0, `2221 passed, 1 skipped` |
| `task ha-2026-11` | Exit 0, `2222 passed` |

## Satellite routing and configuration checks (2026-11-27 UTC)

The repair finds a shared forwarding pipeline across entries. If no pipeline has the name from the selector state, the repair and diagnostics use the preferred pipeline.
Setup refuses VAD and wake-word controls in the pipeline selector field. It ends when you add the fifth satellite.
The pipeline lookup contract checks the preferred pipeline result and the errors for a missing pipeline or store.

A replacement fallback with an unknown destination cannot use the previous entity's local decision.
An event cursor above the protocol limit does not prevent a subscription. The other satellite keeps its correct cursor.
Diagnostics report the selected pipeline's agent without changing fallback metadata or repair issues.
Diagnostics show entry data after HA stops the entry or after a setup error.

The setup and options flow tests give 100 % coverage of `config_flow.py`, with 92 of 92 branches.
Bootstrap tests copy the project files without the Python virtual environments. They do not copy the HA 2026.11 test environment.

## Corpus, probe, and build checks

Corpus fetch checks each hash before it renames a temporary file to its archive or audio name.
If the process stops before the rename, you can run the command again.
The transcript check can repair the pin when the data has a digest from the pending update.

The pipeline probe uses a new connection to remove temporary pipelines if it does not get a response or the socket closes.
The virtual timer check uses the conversation response to make sure that cancellation was satisfactory.
The package check makes sure that the archive has all listed integration files.
The CI check makes sure that the HA and test plugin versions come from the matrix member.
The transcript tests stop the write after the marker rename and after the data rename. After recovery, they check the pin and check for temporary files.

## Measurement and fault tool checks (2026-11-27 UTC)

- The text test sends the timer cancel command after a phase error. If the cancel command gives an error, the output shows its type, also when the error has no message.
- The replay commands for acceptance include the HA counter inputs.
- A hardware fault trial with `PLAYBACK_FAILED` gives an unsatisfactory result.
- The report uses the recorded onset for first-voice steps.
- Replay, recorder, and report files go to locations external to the repository. The tools also refuse a `symlink` destination in the repository. They replace the files only after a complete write and give file access only to the owner. This includes the JSON and Markdown reports.

The regression cases use synthetic data. They do not show hardware acceptance.

The WebSocket and report test files gave 161 satisfactory results with HA 2026.10.4.

## Drift pass 42 corrections (2026-11-27 UTC)

A read-only drift review of the open changes asked for these documentation corrections:
- The reauthentication record names the refusal of a token that a different entry uses, one flow for each entry, and no different repair issue.
- The `server_unhealthy` fallback cause names a timing-store fault.
- The turn records name the HA clock rule for late turn opens.
- The `dependency-transparency` evidence: on 2026-11-27, `git ls-remote --tags origin 'client-v*'` in assist-live-server showed the annotated tags `client-v0.1.0a1` at `f3c1341` and `client-v0.1.0a2` at `477a594` on the public remote. The client publish workflow published those versions from those commits.

## P1 pause replay checks (2026-11-27 UTC)

The base `c8eab3b` did not replay the held-out pause rows.
The replay and report tests gave 269 satisfactory results with HA 2026.10.4.
The new test uses synthetic recordings and test events for `safe` and `fast`.

The first implementation did not count cuts in the margin for the time to receive audio and for `alignment` uncertainty.
The revised test checks cuts in the margin, a decision at its end, and a decision after the remaining words.
It also checks a missing decision time and a missing estimate of the time to receive audio.
The report counts two cuts and two missing observations in six pause trials.
The test gives an unsatisfactory result if the runner does not subtract the `alignment` uncertainty.

Volunteer pause recordings are necessary for P1 acceptance.
These tests do not show hardware acceptance.

## Silver quality checks (2026-11-27 UTC)

The setup and options tables give the purpose and default of each field.
The manifest gives the integration owner.
The last-turn latency sensor reports unavailable when the server health check is unsatisfactory.
The STT and TTS entities can use the fallback engines during the outage.
Each config entry logs one `info` message at the start of a server outage and one when the server is available again.

```sh
uv run --locked coverage run --branch --source=custom_components/assist_live -m pytest tests/ -q
uv run --locked coverage report -m --precision=2
```

With HA 2026.10.4, coverage of statements and branches was 97.08 % overall.
Each of the 16 integration modules was above 95 %.

| Module | Coverage |
|---|---:|
| `__init__.py` | 96.44 % |
| `config_flow.py` | 100.00 % |
| `const.py` | 100.00 % |
| `diagnostics.py` | 98.89 % |
| `entity.py` | 100.00 % |
| `ledger.py` | 96.71 % |
| `llm.py` | 100.00 % |
| `repairs.py` | 100.00 % |
| `routing.py` | 100.00 % |
| `sensor.py` | 100.00 % |
| `settings.py` | 100.00 % |
| `stt.py` | 96.49 % |
| `stt_fallback.py` | 95.87 % |
| `stt_hints.py` | 96.50 % |
| `tts.py` | 95.62 % |
| `tts_fallback.py` | 100.00 % |

The full test run gave `21 failed, 2296 passed, 1 skipped`.
Each failure was in a check for which Gitleaks or a Git worktree is necessary.
The test environment did not have those items.

## HA 2026.11.3 test target (2026-11-27 UTC)

The `ha-2026-11` target uses HA `2026.11.3` and test plugin `0.13.375`.
The other matrix versions stay at `2026.10.1` and `2026.10.4`.
The voice component interfaces and the private functions that the integration uses did not change.
The logger helper alias is necessary for the test plugin.
The TTS conversion test checks that HA does not start FFmpeg for the compatible mono WAV stream.
It also checks that HA sends raw PCM to FFmpeg for stereo conversion.

| Check | Result |
|---|---|
| HA 2026.11.2 suite before the target change | `21 failed, 2279 passed` |
| HA 2026.11.3 suite with the target change | `21 failed, 2279 passed` |
| HA 2026.11.3 preferred pipeline and TTS conversion tests | `5 passed` |
| CI guard tests | `96 passed` |

The suite runner had no Gitleaks or repository Git metadata.
This caused the same 21 failures in the two suite runs.
Three checks found failures before the change: the `2026.11.2` pin, the missing logger alias, and an incorrect mono test result.
The checks found the same faults in copies with the `2026.11.2` override, an incorrect alias name, or a mono condition for `2026.11.2` only.

## Satellite state timing events (2026-11-27 UTC)

The HA state listener sends timing events only for values in `AssistSatelliteState`.
With an open turn, `unavailable` and `unknown` do not cause a callback error or a timing event.
The turn record does not get a `satellite_state` entry for these states.
The contract test checks that `assist-live-client==0.1.0a2` accepts each value in the HA enum.

| Check | Result |
|---|---|
| Listener and client contract tests before the change | `2 failed, 4 passed` |
| `uv run --locked pytest tests/test_runtime_reload.py tests/test_receipt_contract.py -q` | `87 passed` |
| Listener tests without the state filter | `2 failed` |
| HA `2026.10.1` suite | `21 failed, 2303 passed, 1 skipped` |
| HA `2026.10.4` suite | `21 failed, 2303 passed, 1 skipped` |
| HA `2026.11.3` suite | `21 failed, 2304 passed` |

Before the change and without the filter, the two listener tests found `ValueError: invalid event data` in the HA callback log.
The three suites had the same 21 failures in the archive and public-tree checks.
The suite runner had no Gitleaks or repository Git metadata.

## P1 pause position rule (2026-11-27 UTC)

The replay runner uses the stored server sample position if the HA debug WAV fits the external capture.
The runner uses the clock rule when the position or WAV is missing or the fit is not satisfactory.
The P1 report counts rows by rule.

| Check | Result |
|---|---|
| Position rule tests with the clock-only code at `d3e7ea7` | `10 failed` |
| Replay, report, and fault tests with the position rule | `699 passed` |
| Position rule tests with the position uncertainty removed | `1 failed, 9 passed` |
| Full suite without Gitleaks and Git metadata | `21 failed, 2308 passed, 1 skipped` |

The removed uncertainty changed a cut to a non-cut at the pause end.
The tests used simulated device events and synthetic audio data.
No test used a live device.

The first voice check compares the fitted WAV onset with the first voice on the capture.
The report counts pause decisions for each `profile` and does not count trials without a decision in these totals.

| Check | Result |
|---|---|
| First voice and pause count tests before the changes | `8 failed, 1 passed` |
| Replay, report, and fault tests with the changes | `707 passed` |
| First voice tests without the first voice check | `5 failed, 2 passed` |

## P1 replay and TTS event checks (2026-11-27 UTC)

Replay reads `turn_profile` from the test server before and after each P1 run.
If the first check is not satisfactory, replay does not start the trials.
If the last check is not satisfactory, no row from that run is complete.

The report checks for `tts_first_byte` when the same turn has a server TTS event.
On a cache hit without TTS events, the first byte event is not necessary.
The clock rule tests use constant timestamps and check that replay refuses an incorrect time interval.

| Check | Result |
|---|---|
| P1 server setting test at `2c3e7ac` | `1 failed` |
| TTS and clock rule tests at `2c3e7ac` | `3 failed, 6 passed` |
| Replay, report, and HA connection tests | `325 passed` |
| Checks with the last setting check, TTS rule, or duplicate start check removed | `3 failed` |
| Full suite without Gitleaks and Git metadata | `21 failed, 2332 passed, 1 skipped` |
| CI, package, and public data tests with those prerequisites | `176 passed` |

The TTS tests found the three failures at the base. The result of the clock rule tests at the base was satisfactory.
The replay tests use simulated server and device responses. No test used a live device.

## P1 replay error checks (2026-11-27 UTC)

The last `turn_profile` check sets all rows to `complete: false` if the server gives a different value.
The test checks the error code on each row and checks that replay removes `pause_cut` and `pause_rule`.
Two tests check for `TURN_PROFILE_HEALTH_UNAVAILABLE`: HTTP 503 before the trials and incorrect JSON after the trials.

| Check | Result |
|---|---|
| Replay, report, and HA connection tests | `327 passed` |
| Set `complete: false` on the first row only | `1 failed` |
| Keep `pause_cut` or keep `pause_rule` in two different checks | `1 failed` for each check |
| Remove the HTTP status check | `1 failed` |
| Make the P1 report input file | Correct row order, mode `0600`, no file replacement |

## Local brand icon checks (2026-11-28 UTC)

The HA 2026.11 brand reader read the two PNG files from `custom_components/assist_live/brand/`.
The release ZIP contained the two PNG files without changes.
The package and public tree checks examine the PNG signature and the 32 KiB size limit at these two paths.
The public tree check also examines the file contents for private text.

| Check | Result |
| --- | --- |
| Brand tests on `dbb9cd6` | `10 failed`. The ZIP did not contain the two icons. |
| Public tree, CI, and quality scale test files | `187 passed` |
| Remove the PNG signature check | `1 failed` for a text file with an approved name. |
| Make a ZIP without `icon@2x.png` | `1 failed` for the missing file. |
| `task hassfest` | `Integrations: 1`, `Invalid integrations: 0` |
| `task package-check` | `PASS packaging` |

## P1 debug WAV procedure and replay checks (2026-11-28 UTC)

The P1 procedure supplies the device and pipeline for the position rule.
The two `profile` names use the same end-of-turn thresholds.
The design lists `AssistSatelliteState` as a public entity-interface type from the HA documentation.

The replay test uses synthetic WAV data and simulated Docker responses.
One new WAV gives the position rule and a cut. No new WAV or two new WAVs give the clock rule with `no_debug_recording` and no cut.
No test used a live device.

| Check | Result |
|---|---|
| Procedure and replay checks with the commands at `dbb9cd6` | `1 failed, 3 passed` |
| Replay, report, and design tests | `305 passed` |
| Remove the pipeline option from `fast` and accept two new WAVs | `2 failed, 2 passed` |

## Gold integration checks (2026-11-28 UTC)

Reconfigure uses the saved token to read the bindings at the new URL.
The new URL must give access to each configured satellite key.
After a satisfactory check, HA changes only the URL and reloads the entry.
The registry tests check that entity IDs and unique IDs do not change.

The latency sensor is diagnostic and off by default for new entities.
Setup removes devices and their entities if this entry owns them and does not use them.
The config flow uses the HA client session. Errors that users see have translation keys.

| Check | Result |
|---|---|
| Behavior tests at `dbb9cd6` | `6 failed, 11 passed` |
| Integration tests for these changes | `196 passed` |
| Config flow coverage | `106 of 106 branches` |
| Behavior tests with six faults in copies of the code | `6 failed` |
| HA `2026.10.1` suite | `21 failed, 2347 passed, 1 skipped` |
| HA `2026.10.4` suite | `21 failed, 2347 passed, 1 skipped` |
| HA `2026.11.3` suite | `21 failed, 2348 passed` |

The suite runner had no Gitleaks or Git metadata for this repository.
The 21 failures in each suite were in the archive and public data checks.

## Gold review checks (2026-11-28 UTC)

The diagnostic latency sensor stays on by default. Device replay reads its turn state.
A new entry supplies this state after setup.
Reconfigure shows a message from the integration when it changes the server URL.

Cleanup removes an empty fallback device and keeps the native satellite device.
Each device record has one owner. Cleanup does not remove a composite device.

| Check | Result |
|---|---|
| Review tests before the changes | `6 failed` in two runs |
| Integration and replay tests with the changes | `281 passed` |
| Config flow coverage | `106 of 106 branches` |
| HA `2026.10.1` suite | `21 failed, 2350 passed, 1 skipped` |
| HA `2026.10.4` suite | `21 failed, 2350 passed, 1 skipped` |
| HA `2026.11.3` suite | `21 failed, 2351 passed` |
| Archive, CI, and public data tests with their tools | `176 passed` |

Each HA suite had the same 21 failures. The suite runner had no Gitleaks or repository Git metadata.

## HA quality scale: Gold documentation rules (2026-11-28 UTC)

The [setup page](setup.md#devices) and the [user documentation](usage.md) give the information for seven Gold documentation rules.
These rules do not give the integration the Gold level.
The reply test used stock firmware on one Home Assistant Voice Preview Edition. For other satellites, the device list gives the setup requirements.
This change has no new device test.

| Check | Result |
|---|---|
| Documentation tests at `dbb9cd6` | `8 failed, 4 passed`. The seven rule statuses were `todo`. The page with the YAML examples was missing. |
| Documentation, design, and record tests | `29 passed`. The HA automation editor's validator accepts the two examples and checks their `triggers` fields. |
| Markdown targets on the changed user pages | 46 targets are correct. |
| Check with seven changed headings and one incorrect YAML `actions` key | `8 failed`. Each rule check found its missing heading. The HA schema refused the incorrect key. |
| Check with `entity_idd` in `numeric_state` | The first test gave `1 passed` with the incorrect field. The test with the automation editor's validator gave `1 failed`. HA refused `entity_idd`. |

## Replay fit, integration documentation, and HACS checks (2026-11-28 UTC)

The P1 position rule uses three fit windows. If part of a window is not in the capture, replay uses the clock rule.
The debug recording can start before the capture if all three windows and the end of the recording are in the capture.

Client `0.1.0a3` is necessary for the reauthentication plan in the design.
The design and replay pages give `end_sample` as the end-exclusive input prefix length for `final`.
Setup gives the limit on the use of device IDs and satellite keys in one HA instance.
The quality scale distinguishes local maintenance from network health checks.

| Check | Result |
|---|---|
| Fit tests with the code at `a11651b` | `2 failed, 1 passed`. Replay used the position rule for the two clipped windows. |
| Fit tests with limits on the windows | `3 passed`. The fit was complete for the earlier recording start with three full windows. |
| Remove the limits from a copy of the fit code | `2 failed, 1 passed` |
| Replay, fault, integration, documentation, and CI test files | `635 passed` |
| Documentation and HACS setting checks at `a11651b` and after the changes | `6 failed` at the base. `6 passed` after the changes. |
| Change four documentation claims and put the hosted HACS brands skip in a copy | `5 failed, 1 passed`. The local HACS setting did not change. |
| Stock HACS brands validator without network access | The validator accepted the local icon. It did not accept the file list without the icon path when the brands index was empty. |
| Full stock HACS check with `task hacs` | It stopped because it had no GitHub token. The hosted check is pending. |

## Fault qualification and HACS regression tests (2026-11-28 UTC)

The new tests use the code and settings at `82b48bf`.
The fault test uses synthetic samples. It checks the qualification result when the capture does not contain the full fit window.
The HACS test checks the workflow, the local task, and the icon file.
The setup test compares the error message on the setup page with the English translation.

| Check | Result |
|---|---|
| `uv run --locked pytest tests/test_fault_hardware.py tests/test_ci.py tests/test_quality_scale.py -q` | `338 passed` |
| Increase the window limit in a copy of the fit code | Qualification gave `unavailable`, not `correlation_unavailable`. |
| Add the brands skip to the workflow or the local task | The test found each skip. |
| Change the `binding_used` error message on a copy of the setup page | The test did not find the English error message. |

## Repository checks (2026-11-28 UTC)

The public-tree checker accepts a Git commit range and also examines the working tree.
The release check tests the package imports after archive extraction.
The focused tests gave 101 satisfactory results.

## Access token replacement (2026-11-28 UTC)

At setup, the integration reads the server bindings. HTTP 401 starts one reauthentication flow for the entry. HTTP 403 does not start the flow.
The entry stays loaded and the fallback engines answer turns. An HTTP 401 during an event stream connection gives the same result.

The flow checks the replacement token at the same URL. All configured satellite keys are necessary. The flow refuses a token from a different entry on the same server.
The flow saves only the token and reloads the entry one time.

The checks use a wheel built from client `0.1.0a3`. No test changed an HA device.

| Check | Result |
|---|---|
| Behavior tests before the changes at `a11651b` | `14 failed, 127 passed` |
| Integration and fallback tests | `316 passed` |
| Config flow coverage | `114 of 114 branches` |
| Behavior checks with faults in a copy of the code | `6 failed` |
| Strict mypy with the client `py.typed` marker | `44 source files`, no errors. The check refuses a string for the client health timeout. |
| HA `2026.10.1` suite | `21 failed, 2388 passed, 1 skipped` |
| HA `2026.10.4` suite | `21 failed, 2388 passed, 1 skipped` |
| HA `2026.11.3` suite | `21 failed, 2389 passed` |

The same 21 archive and public data checks were unsatisfactory in each suite. The runner had no repository Git metadata or Gitleaks.
The 186 local checks and an archive check of the changed files gave satisfactory results.

With the published PyPI wheel for `assist-live-client==0.1.0a3`, 373 tests gave satisfactory results and strict mypy found no errors in 42 source files.

The reauthentication tests also check requests that open a turn, send an event, stream STT or TTS, or send STT hints. If the server rejects the token, HA starts one flow and the fallback engine answers. HA removes the repair issue after token replacement. The test file gave 21 satisfactory results. Seven checks found faults in a copy of the code.

## Server changes, reply timing, and fault checks

- A change to a different server clears the event cursor and turn recovery data. An equivalent URL keeps them.
- The report keeps the first provider byte. The `delivery` step has no value if the player starts first. The latency check uses the first reply sound from the microphone capture. Report schema version 2 does not accept a version 1 baseline.
- During a server outage, the latency sensor stays unavailable. The fault runner uses the `satellite` field in diagnostics to connect a voice turn to its pipeline run. It does not use a redacted value. It reads the last fault counts after it saves the recording and completes the fault task.

The selected test files gave 431 satisfactory results. The checks used test data and did not use a live device.

## Integration fault checks (2026-11-28 UTC)

Twelve tests gave satisfactory results with the integration code unchanged.
Each test gave an unsatisfactory result with its fault in an isolated copy of the code.
The tests include TTS deadlines, STT fallback, timing events, child device retention, speaker results, and rejected tokens.
The pinned client rejects empty audio frames and out-of-order TTS sentence markers.

## Documentation checks

Checked the setup and test instructions against the current code. The `test_design_links.py` tests gave `2 passed`.

## Satellite diagnostics and endpoint rollback

The diagnostics download, repair issues, and retry log use satellite numbers, not satellite keys. The log check applies only to assist-live loggers. Entity IDs and registry names did not change. The fault runner connects the turn to the latency sensor only if the two have the same Home Assistant device ID.

A change to a different server clears the turn data that earlier versions read. This occurs before Home Assistant saves the new URL and after pending writes end. Tests checked rollback before and after reload. They also checked recovery of the cursor and open turns after re-upgrade. An equivalent URL keeps the saved state.

The selected test files gave 966 satisfactory results. One TTS test did not run because Home Assistant 2026.10 collects the silent PCM before it starts playback. The tests did not use live devices.

The diagnostics download gives a hint count, not a hint digest. Tests used an area with the satellite key as its name. One test made an entity available to Assist and one did not. The count stayed the same when the test changed the area name. Tests also checked that component setup removes repair issues with legacy IDs before a download with no enabled entries.

A stale TTS voice test checked that the repair ID uses a satellite number and the voice, not the satellite key. Its repair text uses only the satellite number. Setup removes the legacy TTS voice IDs and keeps the new IDs.

The selected test files gave 1021 satisfactory results and the same TTS skip. The tests found 17 faults in isolated copies of the code.

## Ordinal and virtual matrix checks

The two test files gave 82 satisfactory results. The tests make sure that ordinal words stay as words. They also make sure that an unavailable announcement does not hide a timer failure. The tests use no live devices.

## Voice reply playback

The ledger keeps playback events from before the reply but does not use them to close a voice turn. The tests checked that the reply keeps the voice turn ID and that an end without a start does not close it. A playback end alone can close an announcement. The selected tests gave 267 satisfactory results.

## Endpoint state and late reply boundaries

A refused URL change keeps the active turn store. A different endpoint does not use the previous endpoint's saved state.
The ledger can close a voice turn if it receives the reply boundary after the two playback markers.
The selected tests gave 222 satisfactory results on each of HA 2026.10.4 and 2026.11.3. The tests found all three faults in isolated copies of the code.

## Rollback of integration files

Tests use the earlier integration to read the new configuration and turn stores. After a server change, the earlier integration reads only the new server's state. With no server change, it keeps the cursor and the open turn ID.
A test also loads the previous configuration from disk after the turn store saves. The next server change uses a higher generation than the turn store.

## TTS start timing

The tests use a controlled clock to check the warning limit, slow saves and opens, and the first text after HA gets the stream.
The boundary test found an incorrect warning limit in a test-only change.
The selected tests gave 205 satisfactory results on HA 2026.10.4 and 206 on HA 2026.11.3.
The HA 2026.10.4 run does not include the FLAC case because this version buffers the silent audio.
Ruff, mypy, and the Git whitespace check gave satisfactory results.

The review tests show that the integration logs after the store lock is free and does not log a different entry's save for this turn.
The first server audio time shows when the integration gets audio, not when HA reads it.
The updated tests gave 250 satisfactory results on HA 2026.10.4 and 251 on HA 2026.11.3.

## Integration mutation checks

Each of the 16 test-only faults gave one unsatisfactory test result. The tests include reply playback, stored turn state, reconfiguration, diagnostics, and repair cleanup.
The four test files gave 138 satisfactory results on HA 2026.10.4 and 138 on HA 2026.11.3. The integration code did not change.

## Wake sound and voice recognition (2026-12-06)

The offline test replayed 103 recorded commands from one Voice PE in a living room.
The same device recorded the chime. The server used the local `parakeet-tdt-0.6b-v2` recognizer and the `safe` turn rules.
Two tests used spoken commands on the device. These results apply to this test only.

The Voice PE audio processor did not remove the chime from the microphone signal.
Most of the chime energy was at 790–940 Hz, in the voice frequency range.
In the tests with a wait, the user spoke about 0.4 s after the chime ended.

The table gives the percentage of commands for which the transcript was the same as the command text.

| Offline test | Result |
|---|---:|
| No chime | 98.0 % |
| Chime in the audio, with a wait | 75.5 % |
| Chime in the audio, with words during the chime | 48–61 % |
| All chime samples set to `0`, with a wait | 89.2 % |
| All chime samples set to `0`, with words during the chime | 6–11 % |
| Chime 24 dB quieter, with words during the chime | 76.8 % |

With the wake sound on, stock ESPHome waited 300 ms, then started to listen without microphone history.
The chime filled the first part of the recording. Four of six commands did not give a satisfactory result in the stock device test.

The mute removed the first words when the user spoke during the chime. The start detector then missed the command.
The cancellation tests used an adaptive filter, fitted subtraction, notch filters, and a combination of these methods.
Cancellation gave no better results than the chime in the audio. The audio processor changed the chime differently in each turn.

The interval from the playback report to the chime in the microphone stream changed between builds. It was approximately 130–290 ms.
The recommended setup keeps **Wake sound** off and uses the LED ring as the listening signal.
The `wake_sound_mute` and `wake_sound_mute_delay_ms` options stay available, but are not recommended.

## Marketplace install check (2026-12-06 UTC)

The trial used the built-in Marketplace from Home Assistant `2026.11.3`.
The core tag points to `92da9f154079459b9e547126f9bd9fce726de16a`.
The image digest and trial commands are in the [Marketplace record](research/q3-marketplace.md#check-again-condition-and-procedure).
The test adapter supplied a Git archive of `b3eea0654986515d65c8ccfc8be10f11f39034cb` and synthetic app metadata.
Each trial ran in a new Docker container without network access.

| Trial | Result |
|---|---|
| Integration | Accepted. The Marketplace wrote the integration manifest. Exit 0. |
| App only | `AppRepositoryError (app_repository)` at registration. No archive request or manifest write. Exit 1. |
| Mixed tree | Accepted the integration. The Marketplace did not write the app files. Exit 0. |
| Archive with an invalid manifest version | `MarketplaceError (installed_manifest_without_version)` at install. The Marketplace removed the written manifest. Exit 1. |

The record check gave `PASS Q3 accepted` and exit 0:

```sh
uv run --no-sync python tools/check_marketplace.py --minimum 2026.11 --report docs/research/q3-marketplace.md --require-accepted
```

This result does not test GitHub access, catalog review, or integration setup.

## HA 2026.12.0 test target (2026-12-07 UTC)

The test matrix includes HA `2026.10.1`, `2026.10.4`, `2026.11.3`, and `2026.12.0`.
The minimum stays at `2026.10.1`. The locked development environment stays at `2026.10.4`.

Use `task ha-2026-12` to install and test the December version.
The full December suite gave `2468 passed`. Pytest reports warnings as errors.
The run used Python `3.14.2` and read the installed HA version before pytest.
This run did not use physical satellites or the next-generation voice preview.

[The latest test plugin on PyPI](https://pypi.org/pypi/pytest-homeassistant-custom-component/0.13.375/json) pins HA `2026.10.4`.
The December task uses the same plugin with overrides for HA, SQLAlchemy, and the Supervisor client library.
The pins come from [Core package metadata](https://pypi.org/pypi/homeassistant/2026.12.0/json) and the [Supervisor manifest](https://github.com/home-assistant/core/blob/2026.12.0/homeassistant/components/hassio/manifest.json).
The test plugin also uses the logger helper adapter from the November task.

## HA 2026.12.2 test target (2026-12-10 UTC)

The December test target moves from HA `2026.12.0` to `2026.12.2`, the newest release.
The test matrix includes HA `2026.10.1`, `2026.10.4`, `2026.11.3`, and `2026.12.2`.
The tests that check December behavior accept each `2026.12` patch release.
The SQLAlchemy and Supervisor client pins do not change: [Core package metadata](https://pypi.org/pypi/homeassistant/2026.12.2/json) and the [Supervisor manifest](https://github.com/home-assistant/core/blob/2026.12.2/homeassistant/components/hassio/manifest.json) give the same versions as for `2026.12.0`.
