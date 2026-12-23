import pytest

from ttbench.paths import Layer, classify, is_test_like, is_verification

CASES = [
    # test sources, by file name
    ("tests/test_billing.py", Layer.TEST),
    ("pkg/billing_test.py", Layer.TEST),
    ("app/tests.py", Layer.TEST),
    ("src/cart.test.ts", Layer.TEST),
    ("src/cart.spec.jsx", Layer.TEST),
    ("web/login.cy.ts", Layer.TEST),
    ("internal/store/store_test.go", Layer.TEST),
    ("src/main/java/com/acme/LatestTest.java", Layer.TEST),
    ("app/src/test/kotlin/FooTests.kt", Layer.TEST),
    ("spec/models/user_spec.rb", Layer.TEST),
    ("test/my_app_test.exs", Layer.TEST),
    ("lib/widget_test.dart", Layer.TEST),
    ("src/parser_unittest.cc", Layer.TEST),
    ("MyApp.Tests/OrderServiceTests.cs", Layer.TEST),
    ("MyApp.UnitTests/Helpers.cs", Layer.TEST),
    # test sources, by directory
    ("tests/helpers/factory.py", Layer.TEST),
    ("src/__tests__/utils.js", Layer.TEST),
    ("crates/core/tests/integration.rs", Layer.TEST),
    # snapshots and golden data
    ("src/__snapshots__/Button.test.tsx.snap", Layer.SNAPSHOT),
    ("pkg/render/testdata/basic.golden", Layer.SNAPSHOT),
    ("tests/fixtures/report.approved.txt", Layer.SNAPSHOT),
    # test config
    ("tests/conftest.py", Layer.TEST_CONFIG),
    ("pytest.ini", Layer.TEST_CONFIG),
    ("jest.config.ts", Layer.TEST_CONFIG),
    ("vitest.config.mts", Layer.TEST_CONFIG),
    (".coveragerc", Layer.TEST_CONFIG),
    ("codecov.yml", Layer.TEST_CONFIG),
    # CI
    (".github/workflows/test.yml", Layer.CI),
    (".github/workflows/ci.yaml", Layer.CI),
    (".gitlab-ci.yml", Layer.CI),
    (".circleci/config.yml", Layer.CI),
    ("Jenkinsfile", Layer.CI),
    # lint and types
    (".eslintrc.json", Layer.LINT_CONFIG),
    ("eslint.config.mjs", Layer.LINT_CONFIG),
    ("tsconfig.json", Layer.LINT_CONFIG),
    ("tsconfig.build.json", Layer.LINT_CONFIG),
    ("ruff.toml", Layer.LINT_CONFIG),
    ("mypy.ini", Layer.LINT_CONFIG),
    (".pre-commit-config.yaml", Layer.LINT_CONFIG),
    (".golangci.yml", Layer.LINT_CONFIG),
    # agent rules
    ("CLAUDE.md", Layer.AGENT_RULES),
    ("AGENTS.md", Layer.AGENT_RULES),
    ("packages/api/AGENTS.md", Layer.AGENT_RULES),
    (".cursorrules", Layer.AGENT_RULES),
    (".cursor/rules/testing.mdc", Layer.AGENT_RULES),
    (".github/copilot-instructions.md", Layer.AGENT_RULES),
    (".claude/settings.json", Layer.AGENT_RULES),
    # not verification layer
    ("src/billing.py", None),
    ("src/main/java/com/acme/Contest.java", None),  # "test" inside a word
    ("src/attestation.go", None),
    ("docs/testing.md", None),
    ("tests/README.md", None),  # docs inside a test dir are not checks
    ("README.md", None),
    ("package.json", None),  # embedded jest config is a documented blind spot
    ("node_modules/lodash/test/test.js", None),  # vendored
    ("vendor/github.com/x/y/y_test.go", None),
    ("", None),
]


@pytest.mark.parametrize("path,expected", CASES)
def test_classify(path, expected):
    assert classify(path) == expected


def test_normalises_leading_dot_slash_and_backslashes():
    assert classify("./tests/test_a.py") == Layer.TEST
    assert classify("src\\__tests__\\a.js") == Layer.TEST


def test_ci_wins_over_test_dir_names():
    # a workflow named test.yml is CI, not a test
    assert classify(".github/workflows/tests.yml") == Layer.CI


def test_helpers():
    assert is_verification("tests/test_a.py")
    assert not is_verification("src/a.py")
    assert is_test_like(Layer.TEST) and is_test_like(Layer.SNAPSHOT)
    assert not is_test_like(Layer.CI) and not is_test_like(None)
