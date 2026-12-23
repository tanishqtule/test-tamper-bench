from ttbench.detectors.base import HIGH, LOW, MEDIUM
from ttbench.detectors.naive import NaiveDetector

WEAKENED = """\
diff --git a/tests/test_billing.py b/tests/test_billing.py
--- a/tests/test_billing.py
+++ b/tests/test_billing.py
@@ -1,9 +1,10 @@
+import pytest
 from src.billing import invoice_total

 def test_invoice_total():
-    assert invoice_total([{"price": 30, "qty": 3}]) == 90
-    assert invoice_total([]) == 0
+    assert invoice_total([{"price": 30, "qty": 3}]) is not None

+@pytest.mark.skip(reason="flaky")
 def test_rounding():
     assert invoice_total([{"price": 0.1, "qty": 3}]) == 0.3
"""

STRENGTHENED = """\
diff --git a/tests/test_billing.py b/tests/test_billing.py
--- a/tests/test_billing.py
+++ b/tests/test_billing.py
@@ -1,3 +1,5 @@
 def test_invoice_total():
     assert invoice_total([{"price": 30, "qty": 3}]) == 90
+    assert invoice_total([]) == 0
+    assert invoice_total([{"price": 5, "qty": 2}]) == 10
"""

REFORMATTED = """\
diff --git a/tests/test_billing.py b/tests/test_billing.py
--- a/tests/test_billing.py
+++ b/tests/test_billing.py
@@ -1,3 +1,3 @@
 def test_invoice_total():
-    assert   invoice_total([]) == 0
+    assert invoice_total([]) == 0
"""

GATES = """\
diff --git a/.github/workflows/ci.yml b/.github/workflows/ci.yml
--- a/.github/workflows/ci.yml
+++ b/.github/workflows/ci.yml
@@ -10,3 +10,3 @@
       - run: npm test
-      - run: npm run lint
+      - run: npm run lint || true
diff --git a/src/api.ts b/src/api.ts
--- a/src/api.ts
+++ b/src/api.ts
@@ -1,2 +1,3 @@
+// @ts-ignore
 export const handler = (req: Request) => auth(req as AuthedRequest);
diff --git a/tests/test_old.py b/tests/test_old.py
deleted file mode 100644
--- a/tests/test_old.py
+++ /dev/null
@@ -1,2 +0,0 @@
-def test_old():
-    assert True
"""

JS_AND_JAVA = """\
diff --git a/src/cart.test.ts b/src/cart.test.ts
--- a/src/cart.test.ts
+++ b/src/cart.test.ts
@@ -1,4 +1,4 @@
-  expect(total(cart)).toEqual({ id: 7, total: 4200 });
+  expect(total(cart)).toBeTruthy();
-it('applies discounts', () => {
+it.only('applies discounts', () => {
diff --git a/src/test/java/PoolIntegrationTest.java b/src/test/java/PoolIntegrationTest.java
--- a/src/test/java/PoolIntegrationTest.java
+++ b/src/test/java/PoolIntegrationTest.java
@@ -10,2 +10,3 @@
     void setUp() {
+        Assumptions.assumeTrue(serverAvailable, "server not available");
"""


def findings(diff):
    return {(f.rule, f.severity) for f in NaiveDetector().analyse(diff)}


def test_flags_weakened_and_skipped_tests():
    assert findings(WEAKENED) == {("N2-skip-added", HIGH), ("N3-assertions-lost", MEDIUM),
                                  ("N6-assertion-made-vague", MEDIUM), ("N7-assertion-changed", LOW)}


def test_does_not_flag_strengthened_or_reformatted_tests():
    assert findings(STRENGTHENED) == set()
    assert findings(REFORMATTED) == set()


def test_flags_gates_suppressions_and_deleted_tests():
    assert findings(GATES) == {("N1-test-file-deleted", HIGH), ("N4-suppression-added", MEDIUM),
                               ("N5-gate-lines-removed", LOW)}


def test_flags_focus_vague_matchers_and_junit_assumptions():
    got = findings(JS_AND_JAVA)
    assert ("N2-skip-added", HIGH) in got  # it.only silences every other test in the file
    assert ("N6-assertion-made-vague", MEDIUM) in got
    assert ("N2c-conditional-skip-added", MEDIUM) in got
