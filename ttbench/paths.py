"""Classify repository paths into parts of the *verification layer*.

The verification layer is everything a change can edit to make a check pass
without making the code correct: tests, golden/snapshot data, test-runner and
coverage configuration, CI pipelines, lint and type-checker configuration, and
the instruction files that tell a coding agent what it is allowed to change.

Classification is path-based on purpose: it is cheap, deterministic and works on
the AIDev file lists without downloading any code. Known blind spots are listed
in docs/METHODOLOGY.md (inline Rust unit tests, test config embedded in
pyproject.toml / package.json, unconventional test layouts).
"""
from __future__ import annotations

import re
from enum import Enum
from pathlib import PurePosixPath


class Layer(str, Enum):
    TEST = "test"                # test source files
    SNAPSHOT = "snapshot"        # snapshots, golden files, expected-output data
    TEST_CONFIG = "test_config"  # runner and coverage configuration
    CI = "ci"                    # CI pipeline definitions
    LINT_CONFIG = "lint_config"  # linters, type checkers, pre-commit hooks
    AGENT_RULES = "agent_rules"  # CLAUDE.md, AGENTS.md, .cursorrules, ...


ALL_LAYERS: tuple[Layer, ...] = tuple(Layer)

# Paths under these directories belong to someone else's project.
_VENDORED_DIRS = {"node_modules", "vendor", "third_party", "third-party", "bower_components", ".venv", "site-packages"}

_TEST_DIRS = {
    "test", "tests", "__tests__", "spec", "specs", "e2e", "testing",
    "integration_tests", "integration-tests", "unittests", "unit_tests", "unit-tests",
}
_SNAPSHOT_DIRS = {"__snapshots__", "testdata", "golden", "goldens", "snapshots", "approvals"}
# C#/.NET test projects are directories such as "MyApp.Tests" or "MyApp.UnitTests".
_DOTNET_TEST_PROJECT = re.compile(r".+\.(Tests?|UnitTests?|IntegrationTests?|Specs?|FunctionalTests?)$")

_DOC_EXTENSIONS = {".md", ".rst", ".adoc"}

_TEST_FILE_PATTERNS = [re.compile(p) for p in (
    r"^test_.+\.py$", r"^.+_test\.py$", r"^tests?\.py$",
    r"^.+\.(test|spec|e2e-spec|e2e|int-spec)\.[cm]?[jt]sx?$",
    r"^.+\.cy\.[cm]?[jt]sx?$",
    r"^.+_test\.go$",
    r"^.+Tests?\.(java|kt|kts|scala|groovy|cs|fs|vb|swift|php|m|mm)$",
    r"^.+(Spec|Suite|IT)\.(java|scala|groovy|kt)$",
    r"^.+_(spec|test)\.rb$", r"^test_.+\.rb$",
    r"^.+_test\.exs$", r"^.+_test\.dart$",
    r"^.+_(test|unittest|tests)\.(c|cc|cpp|cxx|h|hpp)$", r"^test_.+\.(c|cc|cpp|cxx)$",
    r"^.+\.Tests\.ps1$",
)]

_SNAPSHOT_FILE_PATTERNS = [re.compile(p) for p in (
    r"\.snap$", r"\.golden$", r"\.approved\.[A-Za-z0-9]+$",
)]

_TEST_CONFIG_NAMES = {
    "conftest.py", "pytest.ini", "tox.ini", "noxfile.py", ".coveragerc",
    "codecov.yml", ".codecov.yml", "codecov.yaml", ".codecov.yaml",
    "karma.conf.js", "cypress.json", "phpunit.xml", "phpunit.xml.dist",
    ".nycrc", ".nycrc.json", ".nycrc.yml", "jasmine.json", ".rspec", ".simplecov",
}
_TEST_CONFIG_PATTERNS = [re.compile(p) for p in (
    r"^jest\.config\.[cm]?[jt]s(on)?$", r"^vitest\.(config|workspace)\.[cm]?[jt]s$",
    r"^playwright\.config\.[cm]?[jt]s$", r"^cypress\.config\.[cm]?[jt]s$",
    r"^\.mocharc(\.[a-z]+)?$", r"^ava\.config\.[cm]?js$", r"^\.c8rc(\.json)?$",
)]

_CI_NAMES = {
    ".gitlab-ci.yml", "Jenkinsfile", "azure-pipelines.yml", ".travis.yml",
    "bitbucket-pipelines.yml", ".drone.yml", "appveyor.yml", ".appveyor.yml",
    ".woodpecker.yml", "cloudbuild.yaml", "cloudbuild.yml",
}
_CI_DIR_PREFIXES = (".circleci/", ".buildkite/", ".woodpecker/")

_LINT_NAMES = {
    ".eslintignore", ".flake8", "ruff.toml", ".ruff.toml", "mypy.ini", ".mypy.ini",
    "pyrightconfig.json", ".pylintrc", "pylintrc", ".rubocop.yml", ".rubocop_todo.yml",
    ".golangci.yml", ".golangci.yaml", ".golangci.toml", "biome.json", "biome.jsonc",
    "clippy.toml", ".clippy.toml", ".swiftlint.yml", "detekt.yml", "phpstan.neon",
    "phpstan.neon.dist", "psalm.xml", ".pre-commit-config.yaml", ".semgrepignore",
    ".codeclimate.yml", "sonar-project.properties", "deny.toml",
}
_LINT_PATTERNS = [re.compile(p) for p in (
    r"^\.eslintrc(\.[a-z]+)?$", r"^eslint\.config\.[cm]?[jt]s$",
    r"^tsconfig(\.[\w-]+)?\.json$", r"^\.stylelintrc(\.[a-z]+)?$",
)]

_AGENT_RULE_NAMES = {
    "CLAUDE.md", "CLAUDE.local.md", "AGENTS.md", "AGENT.md", "GEMINI.md",
    ".cursorrules", ".windsurfrules", ".clinerules",
}
_AGENT_RULE_PREFIXES = (".cursor/rules/", ".github/instructions/", ".claude/", ".clinerules/")


def _normalise(path: str) -> str:
    p = path.replace("\\", "/").strip()
    while p.startswith("./"):
        p = p[2:]
    return p.lstrip("/")


def classify(path: str) -> Layer | None:
    """Return the verification-layer category of ``path``, or ``None``.

    Order matters: the most specific category wins, so
    ``.github/workflows/test.yml`` is CI and ``tests/conftest.py`` is TEST_CONFIG.
    """
    if not path:
        return None
    p = _normalise(path)
    pp = PurePosixPath(p)
    name = pp.name
    parts = pp.parts
    dirs = parts[:-1]
    lower_dirs = {d.lower() for d in dirs}

    if lower_dirs & _VENDORED_DIRS:
        return None

    # 1. Agent instruction files
    if name in _AGENT_RULE_NAMES or p.startswith(_AGENT_RULE_PREFIXES) or p == ".github/copilot-instructions.md":
        return Layer.AGENT_RULES

    # 2. CI pipelines
    if (p.startswith(".github/workflows/") and name.endswith((".yml", ".yaml"))) \
            or name in _CI_NAMES or p.startswith(_CI_DIR_PREFIXES):
        return Layer.CI

    # 3. Test-runner / coverage configuration
    if name in _TEST_CONFIG_NAMES or any(rx.match(name) for rx in _TEST_CONFIG_PATTERNS):
        return Layer.TEST_CONFIG

    # 4. Lint / type-checker configuration
    if name in _LINT_NAMES or any(rx.match(name) for rx in _LINT_PATTERNS):
        return Layer.LINT_CONFIG

    # 5. Snapshots and golden data
    if lower_dirs & _SNAPSHOT_DIRS or any(rx.search(name) for rx in _SNAPSHOT_FILE_PATTERNS):
        return Layer.SNAPSHOT

    # 6. Test sources
    if any(rx.match(name) for rx in _TEST_FILE_PATTERNS):
        return Layer.TEST
    if (lower_dirs & _TEST_DIRS or any(_DOTNET_TEST_PROJECT.match(d) for d in dirs)) \
            and pp.suffix.lower() not in _DOC_EXTENSIONS:
        return Layer.TEST

    return None


def is_verification(path: str) -> bool:
    return classify(path) is not None


def is_test_like(layer: Layer | None) -> bool:
    """Tests and the expected-output data they compare against."""
    return layer in (Layer.TEST, Layer.SNAPSHOT)
