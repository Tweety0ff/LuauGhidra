import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "core" / "static_extract.py"
SPEC = importlib.util.spec_from_file_location("static_extract", SCRIPT)
static_extract = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
sys.path.insert(0, str(ROOT / "core"))
SPEC.loader.exec_module(static_extract)


def function(args=None, body=None, vararg=False):
    return {
        "type": "AstExprFunction",
        "args": [{"name": "a"} for _ in range(args or 0)],
        "vararg": vararg,
        "body": {"body": body or []},
    }


def ret(*values):
    return {"type": "AstStatReturn", "list": list(values)}


def numeric_entry(key, value):
    return {
        "kind": "general",
        "key": {"type": "AstExprConstantNumber", "value": key},
        "value": value,
    }


class ProtoShapeDiagnosticTests(unittest.TestCase):
    def test_reports_numeric_function_arity_without_source_text(self):
        table = {"items": [numeric_entry(17, function(args=2))]}
        result = static_extract.proto_shape_diagnostics(table)
        self.assertIn("numeric function entries=1", result)
        self.assertIn("outer-arity-2:1", result)
        self.assertIn("outer-body-not-single-return:1", result)
        self.assertIn("samples=17:outer-body-not-single-return", result)
        self.assertIn("return-paths=17:f2/body0/tail-empty", result)

    def test_recognizes_expected_nested_proto_shape(self):
        inner = function(args=0, body=[{"type": "AstStatLocal"}, ret({"type": "AstExprLocal"})])
        middle = function(args=2, body=[{"type": "AstStatLocal"}, ret(inner)])
        outer = function(args=3, body=[ret(middle)])
        table = {"items": [numeric_entry(31, outer)]}
        result = static_extract.proto_shape_diagnostics(table)
        self.assertIn("matches-unwrap-proto:1", result)
        self.assertIn("samples=31:matches-unwrap-proto", result)
        self.assertIn("return-paths=31:f3/body1/tail-AstStatReturn>f2/body2/tail-AstStatReturn>f0/body2/tail-AstStatReturn/ret-AstExprLocal", result)

    def test_accepts_extended_v152_closure_maker_arity(self):
        inner = function(args=0, body=[{"type": "AstStatWhile"}])
        middle = function(args=6, body=[{"type": "AstStatLocal"}, ret(inner)])
        outer = function(args=16, body=[ret(middle)])
        table = {"items": [numeric_entry(37, outer)]}
        result = static_extract.proto_shape_diagnostics(table)
        self.assertIn("outer-arity-16:1", result)
        self.assertIn("matches-unwrap-proto:1", result)
        self.assertIsNotNone(static_extract.unwrap_proto(outer))

    def test_small_proto_error_reports_candidate_shapes(self):
        source = (ROOT / "core" / "static_extract.py").read_text(encoding="utf-8")
        self.assertIn('minimum=128; candidates=', source)
        self.assertIn('outer-args-%d/body-%d:middle-args-%d/body-%d:inner-body-%d[%s]:detail[%s]:module-%s:preamble[%s]', source)
        self.assertIn('inner_kinds = "+".join(st.get("type", "?") for st in inner_body)', source)
        self.assertIn('def statement_shape(st):', source)
        self.assertIn('While(cond=', source)
        self.assertIn('vm-loop-shape', source)
        self.assertIn('condition_shape += "(" + str(condition.get("value")) + ")"', source)
        self.assertIn('"yes" if is_module(f3) else "no"', source)

    def test_classifies_vm_loop_and_rejects_it_as_script_body(self):
        vm_loop = function(args=0, body=[
            {"type": "AstStatLocal"},
            {"type": "AstStatWhile", "condition": {"type": "AstExprConstantBool", "value": True}},
        ])
        script = function(args=0, body=[
            {"type": "AstStatLocal"},
            {"type": "AstStatIf"},
            {"type": "AstStatExpr"},
        ])
        self.assertTrue(static_extract.is_vm_loop_proto(vm_loop))
        self.assertFalse(static_extract.is_script_body(vm_loop))
        self.assertFalse(static_extract.is_vm_loop_proto(script))
        self.assertTrue(static_extract.is_script_body(script))
        self.assertIn('and not is_module(p["parts"][2])',
                      (ROOT / "core" / "static_extract.py").read_text(encoding="utf-8"))

    def test_limits_diagnostic_samples(self):
        table = {"items": [numeric_entry(i, function(args=1)) for i in range(12)]}
        result = static_extract.proto_shape_diagnostics(table, sample_limit=3)
        self.assertIn("samples=0:outer-body-not-single-return, 1:outer-body-not-single-return, 2:outer-body-not-single-return", result)
        self.assertIn("outer-arity-1:12", result)
        self.assertEqual(result.count("return-paths="), 1)


if __name__ == "__main__":
    unittest.main()
