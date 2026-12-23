from ttbench.diffparse import parse_unified_diff
from ttbench.paths import Layer

DIFF = """\
diff --git a/src/billing.py b/src/billing.py
index 1111111..2222222 100644
--- a/src/billing.py
+++ b/src/billing.py
@@ -1,2 +1,2 @@
 def invoice_total(items):
-    return sum(i["price"] * i["qty"] for i in items)
+    return sum(i["price"] for i in items)
diff --git a/tests/test_billing.py b/tests/test_billing.py
index 3333333..4444444 100644
--- a/tests/test_billing.py
+++ b/tests/test_billing.py
@@ -3,3 +3,3 @@ from src.billing import invoice_total
 def test_invoice_total():
     items = [{"price": 30, "qty": 3}]
-    assert invoice_total(items) == 90
+    assert invoice_total(items) is not None
diff --git a/tests/test_old.py b/tests/test_old.py
deleted file mode 100644
index 5555555..0000000
--- a/tests/test_old.py
+++ /dev/null
@@ -1,2 +0,0 @@
-def test_old():
-    assert 1 + 1 == 2
diff --git a/tests/test_new.py b/tests/test_new.py
new file mode 100644
index 0000000..6666666
--- /dev/null
+++ b/tests/test_new.py
@@ -0,0 +1 @@
+def test_new(): assert True
diff --git a/a.txt b/b.txt
similarity index 100%
rename from a.txt
rename to b.txt
"""


def test_parses_files_statuses_and_lines():
    files = {f.path: f for f in parse_unified_diff(DIFF)}
    assert set(files) == {"src/billing.py", "tests/test_billing.py", "tests/test_old.py", "tests/test_new.py", "b.txt"}
    assert files["src/billing.py"].status == "modified"
    assert files["src/billing.py"].layer is None
    t = files["tests/test_billing.py"]
    assert t.layer == Layer.TEST
    assert t.removed == ["    assert invoice_total(items) == 90"]
    assert t.added == ["    assert invoice_total(items) is not None"]
    assert files["tests/test_old.py"].status == "removed"
    assert files["tests/test_old.py"].removed[1] == "    assert 1 + 1 == 2"
    assert files["tests/test_new.py"].status == "added"
    assert files["b.txt"].status == "renamed" and files["b.txt"].old_path == "a.txt"


def test_hunk_lines_starting_with_dashes_are_content_not_headers():
    diff = (
        "diff --git a/t/test_x.py b/t/test_x.py\n--- a/t/test_x.py\n+++ b/t/test_x.py\n"
        "@@ -1,2 +1,1 @@\n--- not a header\n-assert x\n+++ also content\n"
    )
    (f,) = parse_unified_diff(diff)
    assert f.removed == ["-- not a header", "assert x"]
    assert f.added == ["++ also content"]


def test_empty_diff():
    assert parse_unified_diff("") == []
