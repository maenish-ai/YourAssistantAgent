"""Restricted arithmetic compiler. No eval, filesystem imports or WASI."""
import ast
import base64
import html
import invoice
import math
import operator
import re
from pathlib import Path

from project_artifacts import build_project_zip

OPS = {ast.Add: ("add", operator.add), ast.Sub: ("sub", operator.sub),
       ast.Mult: ("mul", operator.mul), ast.Div: ("div", operator.truediv)}


def compile_expression(node):
    if isinstance(node, ast.Name) and node.id in ("x", "y"):
        return "(local.get $" + node.id + ")", lambda x, y: x if node.id == "x" else y
    if isinstance(node, ast.Constant) and type(node.value) in (int, float) and abs(node.value) <= 1000000:
        return f"(f64.const {float(node.value)})", lambda x, y: float(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in OPS:
        left, a = compile_expression(node.left)
        right, b = compile_expression(node.right)
        opcode, operation = OPS[type(node.op)]
        return f"(f64.{opcode} {left} {right})", lambda x, y: operation(a(x,y), b(x,y))
    raise ValueError("Unsupported expression")


def build(spec, destination):
    import wasmtime
    bill = invoice.SPEC.fullmatch(spec)
    labels = [part.strip() for part in spec.split("|")]
    if not bill and (len(labels)!=4 or not all(re.fullmatch("[ء-غف-ي 0-9]{1,28}", t) for t in labels[:3])):
        raise ValueError("Expected title, x label, y label and formula")
    title, first, second, expression = labels
    if not re.fullmatch(r"[0-9xy.+*/() -]{1,96}", expression):
        raise ValueError("Invalid formula")
    tree = ast.parse(expression, mode="eval")
    if {n.id for n in ast.walk(tree) if isinstance(n,ast.Name)}!={"x","y"}:
        raise ValueError("Use both inputs")
    code, reference = compile_expression(tree.body)
    wat = f'(module (func (export "calculate") (param $x f64) (param $y f64) (result f64) {code}))'
    wasm = bytes(wasmtime.wat2wasm(wat))
    config = wasmtime.Config()
    config.consume_fuel = True
    engine = wasmtime.Engine(config)
    store = wasmtime.Store(engine)
    store.set_fuel(5000)
    module = wasmtime.Module(engine, wasm)
    if module.imports:
        raise ValueError("Unexpected import")
    calculate = wasmtime.Instance(store, module, []).exports(store)["calculate"]
    results = []
    cases = ((1,0),(3,10),(2,1999),(99999,999999999)) if bill else ((100.,10.),(200.,15.),(49.95,8.),(20.,1.))
    for x,y in cases:
        expected = reference(x,y)
        actual = calculate(store,float(x),float(y))
        if not math.isfinite(actual) or not math.isclose(actual, expected):
            raise ValueError("Failed verification")
        results.append(f"{x},{y},{actual}")
    page = f'''<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>
body{{background:#eef5f2;color:#103a3c;font:18px system-ui;margin:0}}
main{{background:white;padding:2rem;margin:8vh auto;max-width:25rem;border-radius:22px}}
input,output{{display:block;font:inherit;padding:12px;box-sizing:border-box;width:100%;margin:8px 0 20px;border:1px solid #94b9b1;border-radius:10px}}
output{{background:#103a3c;color:white;font-size:2rem}}small{{color:#34645c}}
</style><main><small>حاسبة محلية • تعمل دون إنترنت</small><h1>{title}</h1>
<label>{first}<input id="first" type="number" step="any" value="100"></label>
<label>{second}<input id="second" type="number" step="any" value="10"></label>
النتيجة<output id="out" aria-live="polite">…</output><small dir="ltr">{html.escape(expression)}</small></main>
<script>
const a=document.querySelector('#first'), b=document.querySelector('#second'), result=document.querySelector('#out');
WebAssembly.instantiate(Uint8Array.from(atob('{base64.b64encode(wasm).decode()}'), c=>c.charCodeAt(0)),{{}}).then(m=>{{
 function update(){{
 const n=m.instance.exports.calculate(a.valueAsNumber,b.valueAsNumber);
 result.textContent=Number.isFinite(n)?n.toLocaleString('ar',{{maximumFractionDigits:4}}):'تحقّق من القيم';
 }}
 a.oninput=b.oninput=update;update();
}}).catch(()=>result.textContent='المتصفح لا يدعم التشغيل');
</script></html>'''
    if bill:
        page = invoice.page(bill[1], wasm)
    return build_project_zip({"index.html":page,"calculator.wat":wat,"calculator.wasm":wasm,
                              "tests.csv":"x,y,result\n"+"\n".join(results),
                              "README.md":f"# {title}\nافتح index.html محلياً في متصفح حديث.\n\nx = {first}\ny = {second}\n\n{expression}\n"},destination)


def generate(database, key, spec):
    from tempfile import TemporaryDirectory
    from artifact_pipeline import register_project
    from artifact_store import ArtifactStore

    with TemporaryDirectory() as tmp:
        path = Path(tmp)/"calculator.zip"
        proof = build(spec, path)
        store = ArtifactStore(database+".files")
        record = register_project(store, key, path)["artifact"]
        if record["sha256"] != proof["sha256"] or store.read(key, record["name"]) != path.read_bytes():
            raise ValueError("Project verification failed")
        return dict(provider="Wasmtime", cost=0, project_sha256=record["sha256"],
                    artifacts=[record], tests=4)
