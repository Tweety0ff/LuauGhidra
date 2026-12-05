#!/usr/bin/env python3
"""Static extractor for the *second chunk* of Luraph v15.2 scripts.

The first Luraph stage unpacks a second Lua chunk of the shape

    return setmetatable({ <VM helpers>, [N] = function(C,O,p) return function(...) ... end end, ... }, {}):X(...)

The numeric closure makers hold the real script as (minified) Luau source; only
a few helper calls (`C:QH(..)`, `C[20](..)`, ...) hide it. This tool parses the
chunk with luau-ast, cuts the script protos out, resolves the helper calls back
to plain Luau and prints the result.

usage: static_extract.py <chunk.luau> <out.lua>
exit:  0 = ok, 2 = chunk has no extractable script
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import luauast  # noqa: E402
import backend  # noqa: E402

PREAMBLE = """local function __unpackn(t)
  return table.unpack(t, 1, t.n)
end
local function __setmulti(t, off, ...)
  local v = table.pack(...)
  table.move(v, 1, v.n, off + 1, t)
end
local function __append(dst, off, v)
  for i = 1, v.n do
    dst[off + i] = v[i]
  end
  dst.n = off + v.n
end
local function __scope(a, b, slots)
  return slots
end
"""


def loc_range(node):
    a, b = node["location"].split(" - ")
    return int(a.split(",")[1]), int(b.split(",")[1])


def walk(node, fn):
    """Post-order walk that lets `fn` replace nodes."""
    if isinstance(node, dict):
        for k, v in list(node.items()):
            if k == "location":
                continue
            node[k] = walk(v, fn)
        return fn(node)
    if isinstance(node, list):
        for i, v in enumerate(node):
            node[i] = walk(v, fn)
    return node


def find_vm_table(root):
    """`return setmetatable({...}, {}):X(...)` -> the helper table node."""
    body = root.get("body") or []
    if len(body) != 1 or body[0]["type"] != "AstStatReturn" or not body[0]["list"]:
        return None
    call = body[0]["list"][0]
    if call["type"] != "AstExprCall" or call["func"]["type"] != "AstExprIndexName":
        return None
    inner = call["func"]["expr"]
    if inner["type"] != "AstExprCall" or inner["func"].get("global") != "setmetatable":
        return None
    if not inner["args"] or inner["args"][0]["type"] != "AstExprTable":
        return None
    return inner["args"][0]


def key_of(item):
    k = item.get("key")
    if item["kind"] == "record":
        return k["value"] if k else None
    if item["kind"] == "general" and k and k["type"] == "AstExprConstantNumber":
        return int(k["value"])
    return None


def builtin_map(table):
    """numeric key -> AST node of the builtin it aliases (string.match, pcall, ...)."""
    out = {}
    for it in table["items"]:
        k = key_of(it)
        v = it["value"]
        if isinstance(k, int) and v["type"] in ("AstExprGlobal", "AstExprIndexName") and \
                (v["type"] == "AstExprGlobal" or v["expr"]["type"] == "AstExprGlobal"):
            out[k] = v
    return out


def text_of(src, node):
    a, b = loc_range(node)
    return src[a:b]


def find_helpers(table, src, bmap):
    """Recognise the four helper methods by their *shape* (names are random per script)."""
    pack_keys = {k for k, v in bmap.items() if v["type"] == "AstExprIndexName" and v["index"] == "pack"
                 and v["expr"].get("global") == "table"}
    unpack_keys = {k for k, v in bmap.items() if v.get("global") == "unpack"
                   or (v["type"] == "AstExprIndexName" and v["index"] == "unpack")}
    helpers = {}
    for it in table["items"]:
        k = key_of(it)
        v = it["value"]
        if not isinstance(k, str) or v["type"] != "AstExprFunction":
            continue
        t = re.sub(r"\s+", "", text_of(src, v))
        nargs = len(v["args"])
        m = re.fullmatch(r"function\(\w+,(\w+)\)return\w+\[(\d+)\]\(\1,1,\1\.n\);?end", t)
        if m and int(m.group(2)) in unpack_keys and nargs == 2:
            helpers[k] = "__unpackn"
            continue
        if v.get("vararg") and nargs == 3 and re.search(r"=\w+\[(\d+)\]\(\.\.\.\)", t) and \
                int(re.search(r"=\w+\[(\d+)\]\(\.\.\.\)", t).group(1)) in pack_keys and ".n,p+1" in t.replace(" ", "") or \
                (v.get("vararg") and nargs == 3 and re.search(r"local\w+=\w+\[(\d+)\]\(\.\.\.\);\w+\[\d+\]\(\w+,1,\w+\.n,\w+\+1,\w+\);?end$", t)
                 and int(re.search(r"\[(\d+)\]\(\.\.\.\)", t).group(1)) in pack_keys):
            helpers[k] = "__setmulti"
            continue
        if nargs == 4 and re.fullmatch(r"function\(\w+,\w+,(\w+),(\w+)\)for\w+=1,\2\.n,1do\w+\[\1\+\w+\]=\2\[\w+\];end;\w+\.n=\1\+\2\.n;?end", t):
            helpers[k] = "__append"
            continue
        if nargs == 7 and "[-2]" in t and "[-1]" in t:
            helpers[k] = "__scope"
            continue
    return helpers


def is_zero_arg_fn(n):
    return n is not None and n["type"] == "AstExprFunction" and not n["args"] and not n.get("vararg")


def unwrap_proto(fn):
    """function(C,O,p) [stmts] return function(a,b,c,d) [preamble] return function() BODY end end end
    -> (f1, f2, f3, preamble_statements) or None."""
    # v15.2 closure makers may carry extra captured/runtime parameters.
    # The first argument remains the VM context used by resolve().
    if fn["type"] != "AstExprFunction" or len(fn["args"]) < 1:
        return None
    b1 = fn["body"]["body"]
    if len(b1) != 1 or b1[0]["type"] != "AstStatReturn" or len(b1[0]["list"]) != 1:
        return None
    f2 = b1[0]["list"][0]
    if f2["type"] != "AstExprFunction":
        return None
    b2 = f2["body"]["body"]
    if not b2 or b2[-1]["type"] != "AstStatReturn" or len(b2[-1]["list"]) != 1:
        return None
    f3 = b2[-1]["list"][0]
    if not is_zero_arg_fn(f3):
        return None
    return fn, f2, f3, b2[:-1]


def is_vm_loop_proto(f3):
    """Return true for the common decoder-loop closure, not user script code."""
    body = f3["body"]["body"]
    return (
        len(body) == 2
        and body[0].get("type") == "AstStatLocal"
        and body[1].get("type") == "AstStatWhile"
        and (body[1].get("condition") or {}).get("type") == "AstExprConstantBool"
    )


def is_script_body(f3):
    """Reject closure wrappers whose inner function only initializes a loop."""
    body = f3["body"]["body"]
    return any(st.get("type") != "AstStatLocal" for st in body)


def is_module(f3):
    """body = `local p = {} ... return p`"""
    b = f3["body"]["body"]
    if len(b) < 2 or b[-1]["type"] != "AstStatReturn" or len(b[-1]["list"]) != 1:
        return False
    r = b[-1]["list"][0]
    return r["type"] == "AstExprLocal"


def resolve(proto, bmap, helpers, table_helper_names):
    f1 = proto[0]
    cloc = f1["args"][0]["location"]

    def is_c(n):
        return n["type"] == "AstExprLocal" and n["local"]["location"] == cloc

    def fix(n):
        t = n["type"]
        if t == "AstExprCall":
            f = n["func"]
            if f["type"] == "AstExprIndexName" and f.get("op") == ":" and is_c(f["expr"]) \
                    and f["index"] in helpers:
                n["func"] = {"type": "AstExprGlobal", "global": helpers[f["index"]]}
                # `C:QH(x)` passes self implicitly: args stay as written
        elif t == "AstExprIndexExpr":
            if is_c(n["expr"]) and n["index"]["type"] == "AstExprConstantNumber":
                k = int(n["index"]["value"])
                if k in bmap:
                    return json.loads(json.dumps(bmap[k]))
        return n

    return walk(f1["body"], fix) and f1


def render_body(fn3, indent_depth):
    p = luauast.Printer("  ")
    p.block(fn3["body"], indent_depth)
    return "\n".join(p.lines)


def parse_errors(text):
    """[(line0, col0, message)] from luau-ast, [] when the text parses."""
    import tempfile
    import harness
    fd, path = tempfile.mkstemp(suffix=".lua")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(text.encode("latin-1"))
        r = harness.run_luau_ast(path)
    finally:
        os.remove(path)
    if r.returncode == 0:
        return []
    err = r.stderr.decode("latin-1")
    found = re.findall(r"\((\d+), (\d+)\) - \(\d+, \d+\) - ([^\n]+)", err)
    if not found:
        raise SyntaxError(err.strip()[:500] or "luau-ast failed")
    return [(int(a), int(b), m) for a, b, m in found]


def repair_ambiguous(text, max_rounds=50):
    """Luau refuses `stmt\n(expr).x = y` as ambiguous: put the `;` exactly where it complains."""
    for _ in range(max_rounds):
        errs = parse_errors(text)
        if not errs:
            return text
        lines = text.split("\n")
        fixed = 0
        for ln, col, msg in sorted(set(errs), reverse=True):
            if "Ambiguous syntax" in msg and ln < len(lines) and lines[ln][col:col + 1] == "(":
                lines[ln] = lines[ln][:col] + ";" + lines[ln][col:]
                fixed += 1
        if not fixed:
            raise SyntaxError("not valid Luau: " + "; ".join("(%d,%d) %s" % e for e in errs[:3]))
        text = "\n".join(lines)
    raise SyntaxError("too many ambiguity repairs")


def proto_shape_diagnostics(table, sample_limit=8):
    """Describe numeric function entry shapes without exposing source text."""
    reasons = {}
    samples = []
    paths = []
    numeric_functions = 0

    def reject(reason, key, fn=None):
        reasons[reason] = reasons.get(reason, 0) + 1
        if len(samples) < sample_limit:
            samples.append("%s:%s" % (key, reason))
            if fn is not None:
                paths.append("%s:%s" % (key, return_function_path(fn)))

    def return_function_path(fn, limit=6):
        """Summarise only function arities and statement/return node types."""
        parts = []
        current = fn
        for depth in range(limit):
            if not isinstance(current, dict) or current.get("type") != "AstExprFunction":
                break
            args = current.get("args") or []
            body = ((current.get("body") or {}).get("body") or [])
            tail = body[-1] if body else {}
            tail_values = tail.get("list") or [] if tail.get("type") == "AstStatReturn" else []
            returned = tail_values[0] if len(tail_values) == 1 else None
            parts.append("f%d/body%d/tail-%s" % (
                len(args), len(body), tail.get("type", "empty")
            ))
            if not isinstance(returned, dict) or returned.get("type") != "AstExprFunction":
                if returned is not None:
                    parts[-1] += "/ret-" + returned.get("type", "unknown")
                break
            current = returned
        return ">".join(parts)

    for item in table.get("items") or []:
        key = key_of(item)
        value = item.get("value") or {}
        if not isinstance(key, int) or value.get("type") != "AstExprFunction":
            continue
        numeric_functions += 1
        args = value.get("args") or []
        body = ((value.get("body") or {}).get("body") or [])
        if not args:
            reject("outer-arity-0", key, value)
            continue
        if len(args) != 3:
            reason = "outer-arity-%d" % len(args)
            reasons[reason] = reasons.get(reason, 0) + 1
        if len(body) != 1 or body[0].get("type") != "AstStatReturn":
            reject("outer-body-not-single-return", key, value)
            continue
        first_returns = body[0].get("list") or []
        if len(first_returns) != 1 or first_returns[0].get("type") != "AstExprFunction":
            reject("outer-return-not-function", key, value)
            continue
        second = first_returns[0]
        second_body = ((second.get("body") or {}).get("body") or [])
        if not second_body or second_body[-1].get("type") != "AstStatReturn":
            reject("middle-body-no-final-return", key, value)
            continue
        second_returns = second_body[-1].get("list") or []
        if len(second_returns) != 1 or second_returns[0].get("type") != "AstExprFunction":
            reject("middle-return-not-function", key, value)
            continue
        third = second_returns[0]
        if third.get("args") or third.get("vararg"):
            reject("inner-function-not-zero-arg", key, value)
            continue
        reject("matches-unwrap-proto", key, value)

    summary = "numeric function entries=%d" % numeric_functions
    if reasons:
        summary += "; shapes=" + ", ".join(
            "%s:%d" % (name, count) for name, count in sorted(reasons.items())
        )
    if samples:
        summary += "; samples=" + ", ".join(samples)
    if paths:
        summary += "; return-paths=" + ", ".join(paths)
    return summary


def extract(src):
    root = luauast.parse(src)
    table = find_vm_table(root)
    if table is None:
        raise ValueError("chunk is not a Luraph v15.2 second stage")
    bmap = builtin_map(table)
    helpers = find_helpers(table, src, bmap)

    protos = []
    for it in table["items"]:
        k = key_of(it)
        if not isinstance(k, int) or it["value"]["type"] != "AstExprFunction":
            continue
        u = unwrap_proto(it["value"])
        if u:
            a, b = loc_range(it["value"])
            protos.append({"key": k, "size": b - a, "parts": u})
    if not protos:
        raise ValueError("no script protos found (" + proto_shape_diagnostics(table) + ")")

    # Decoder closures often have a much larger source span than the actual
    # script. Their inner function is only `local state; while true do ...`,
    # so exclude that VM-loop shape before choosing the main script proto.
    script_protos = [p for p in protos
                     if not is_vm_loop_proto(p["parts"][2])
                     and not is_module(p["parts"][2])
                     and is_script_body(p["parts"][2])]
    if not script_protos:
        raise ValueError("no non-VM script proto found (" + proto_shape_diagnostics(table) + ")")
    main = max(script_protos, key=lambda x: x["size"])
    libs = [p for p in protos if p is not main and is_module(p["parts"][2]) and p["size"] > 4096]
    libs.sort(key=lambda p: p["key"])
    # Keep a small lower bound against selecting trivial wrapper closures.
    if main["size"] < 128:
        candidates = []
        for p in sorted(protos, key=lambda x: x["size"], reverse=True)[:8]:
            f1, f2, f3, pre = p["parts"]
            inner_body = f3["body"]["body"]
            middle_body = f2["body"]["body"]
            inner_kinds = "+".join(st.get("type", "?") for st in inner_body) or "empty"
            middle_kinds = "+".join(st.get("type", "?") for st in middle_body[:-1]) or "none"

            def statement_shape(st):
                kind = st.get("type", "?")
                if kind == "AstStatLocal":
                    values = st.get("values") or []
                    value_kinds = "+".join(v.get("type", "?") for v in values) or "none"
                    return "Local(values=" + value_kinds + ")"
                if kind == "AstStatWhile":
                    condition = st.get("condition") or {}
                    block = st.get("body") or {}
                    body = block.get("body") or []
                    body_kinds = "+".join(x.get("type", "?") for x in body) or "empty"
                    condition_shape = condition.get("type", "?")
                    if condition_shape == "AstExprConstantBool":
                        condition_shape += "(" + str(condition.get("value")) + ")"
                    return "While(cond=" + condition_shape + ",body=" + body_kinds + ")"
                return kind

            inner_detail = "+".join(statement_shape(st) for st in inner_body) or "empty"
            inner_loop = (
                len(inner_body) == 2
                and inner_body[0].get("type") == "AstStatLocal"
                and inner_body[1].get("type") == "AstStatWhile"
                and (inner_body[1].get("condition") or {}).get("type") == "AstExprConstantBool"
            )
            candidate_kind = "vm-loop-shape" if inner_loop else "body-shape"
            candidates.append(
                "%s:%s:size-%d:outer-args-%d/body-%d:middle-args-%d/body-%d:inner-body-%d[%s]:detail[%s]:module-%s:preamble[%s]"
                % (p["key"], candidate_kind, p["size"], len(f1["args"]), len(f1["body"]["body"]),
                   len(f2["args"]), len(middle_body), len(inner_body), inner_kinds, inner_detail,
                   "yes" if is_module(f3) else "no", middle_kinds)
            )
        raise ValueError("script proto too small (minimum=128; candidates="
                         + ", ".join(candidates) + ")")

    for p in libs + [main]:
        resolve(p["parts"], bmap, helpers, None)

    # main: `local M = p[N]` preamble slots (module wiring)
    main_f1, main_f2, main_f3, pre = main["parts"]
    out = [PREAMBLE.rstrip("\n")]
    pn = ", ".join(a["name"] for a in main_f1["args"])
    out.append("local %s = %s" % (pn, ", ".join(["{}"] * len(main_f1["args"]))))

    slot_names = []
    for st in pre:
        if st["type"] == "AstStatLocal" and len(st["vars"]) == 1 and st["values"] and \
                st["values"][0]["type"] == "AstExprIndexExpr" and \
                st["values"][0]["index"]["type"] == "AstExprConstantNumber":
            slot_names.append((int(st["values"][0]["index"]["value"]), st["vars"][0]["name"]))
    slot_names.sort()

    lib_vars = []
    for i, lib in enumerate(libs):
        name = "__lib" if i == 0 else "__lib%d" % (i + 1)
        lib_vars.append(name)
        out.append("local %s = (function()" % name)
        out.append(render_body(lib["parts"][2], 1))
        out.append("end)()")
    for (slot, vname), lv in zip(slot_names, lib_vars):
        out.append("local %s = %s" % (vname, lv))

    out.append("local __main = (function()")
    out.append(render_body(main_f3, 1))
    out.append("end)")
    out.append("return __main()")
    text = repair_ambiguous("\n".join(out) + "\n")
    return text, {"main_key": main["key"], "libs": [l["key"] for l in libs],
                                    "protos": len(protos), "helpers": helpers}


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 1
    src = open(sys.argv[1], encoding="latin-1").read()
    try:
        text, info = backend.run_big_stack(extract, src)
    except (ValueError, SyntaxError, RuntimeError) as e:
        sys.stderr.write("static-extract: %s\n" % e)
        return 2
    with open(sys.argv[2], "wb") as f:
        f.write(text.encode("latin-1"))
    sys.stderr.write("static-extract: main=[%s] libs=%s protos=%d lines=%d\n" % (
        info["main_key"], info["libs"], info["protos"], text.count("\n")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
