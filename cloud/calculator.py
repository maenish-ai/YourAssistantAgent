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

VARIABLES = "xyzabc"
OPS = {ast.Add: ("add", operator.add), ast.Sub: ("sub", operator.sub),
       ast.Mult: ("mul", operator.mul), ast.Div: ("div", operator.truediv)}


def compile_expression(node):
    if isinstance(node, ast.Name) and node.id in VARIABLES:
        return "(local.get $" + node.id + ")", lambda values: values[node.id]
    if isinstance(node, ast.Constant) and type(node.value) in (int, float) and abs(node.value) <= 1000000:
        return f"(f64.const {float(node.value)})", lambda values: float(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in OPS:
        left, a = compile_expression(node.left)
        right, b = compile_expression(node.right)
        opcode, operation = OPS[type(node.op)]
        return f"(f64.{opcode} {left} {right})", lambda values: operation(a(values), b(values))
    raise ValueError("Unsupported expression")


def build(spec, destination):
    import wasmtime
    bill = invoice.SPEC.fullmatch(spec)
    labels = [part.strip() for part in spec.split("|")]
    if not bill and (not 4 <= len(labels) <= len(VARIABLES)+2 or not all(re.fullmatch("[ء-غف-ي 0-9]{1,28}", t) for t in labels[:-1])):
        raise ValueError("Expected title, input labels and formula")
    title, *fields, expression = labels
    names = VARIABLES[:len(fields)]
    if not bill and len(set(fields)) != len(fields):
        raise ValueError("Duplicate input labels")
    if not re.fullmatch(r"[0-9xyzabc.+*/() -]{1,96}", expression):
        raise ValueError("Invalid formula")
    tree = ast.parse(expression, mode="eval")
    if {n.id for n in ast.walk(tree) if isinstance(n,ast.Name)}!=set(names):
        raise ValueError("Use all declared inputs")
    code, reference = compile_expression(tree.body)
    parameters = " ".join(f"(param ${name} f64)" for name in names)
    wat = f'(module (func (export "calculate") {parameters} (result f64) {code}))'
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
    for i, pair in enumerate(cases):
        values = (*pair, *(float(3 + i + 11*j) for j in range(len(fields)-2)))
        expected = reference(dict(zip(names, values)))
        actual = calculate(store, *map(float, values))
        if not math.isfinite(actual) or not math.isclose(actual, expected):
            raise ValueError("Failed verification")
        results.append(",".join(map(str, (*values, actual))))
    controls = "".join(
        f'<label>{label} ({name})<input type="number" step="any" value="{value}"></label>'
        for label, name, value in zip(fields, names, (100,10,3,14,25,36)))
    legend = "\n".join(f"{name} = {label}" for name,label in zip(names,fields))
    page = f'''<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>
body{{background:#eef5f2;color:#103a3c;font:18px system-ui;margin:0}}
main{{background:white;padding:2rem;margin:8vh auto;max-width:25rem;border-radius:22px}}
input,output{{display:block;font:inherit;padding:12px;box-sizing:border-box;width:100%;margin:8px 0 20px;border:1px solid #94b9b1;border-radius:10px}}
output{{background:#103a3c;color:white;font-size:2rem}}small{{color:#34645c}}
</style><main><small>حاسبة محلية • تعمل دون إنترنت</small><h1>{title}</h1>
{controls}
النتيجة<output id="out" aria-live="polite">…</output><small dir="ltr">{html.escape(expression)}</small></main>
<script>
const inputs=Array.from(document.querySelectorAll('input')), result=document.querySelector('#out');
WebAssembly.instantiate(Uint8Array.from(atob('{base64.b64encode(wasm).decode()}'), c=>c.charCodeAt(0)),{{}}).then(m=>{{
 function update(){{
 const n=m.instance.exports.calculate(...inputs.map(input=>input.valueAsNumber));
 result.textContent=Number.isFinite(n)?n.toLocaleString('ar',{{maximumFractionDigits:4}}):'تحقّق من القيم';
 }}
 inputs.forEach(input=>input.oninput=update);update();
}}).catch(()=>result.textContent='المتصفح لا يدعم التشغيل');
</script></html>'''
    if bill:
        page = invoice.page(bill[1], wasm)
    return build_project_zip({"index.html":page,"calculator.wat":wat,"calculator.wasm":wasm,
                              "tests.csv":",".join(names)+",result\n"+"\n".join(results),
                              "README.md":f"# {title}\nافتح index.html محلياً في متصفح حديث.\n\n{legend}\n\n{expression}\n"},destination)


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
