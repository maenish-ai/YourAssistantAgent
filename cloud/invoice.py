"""Offline itemized invoices. Only the validated shop name varies."""
import base64
import re

SPEC = re.compile(r"حاسبة فواتير(?: ([ء-غف-ي0-9 ]{1,40}))? \| الكمية \| السعر بالسنت \| x\*y")


def propose(request):
    match = re.fullmatch(r"(?:حاسبة )?فواتير(?: باسم (.+))?", request)
    if not match:
        return None
    shop = match[1]
    if shop and not re.fullmatch(r"[ء-غف-ي0-9 ]{1,40}", shop):
        return "clarify", "اكتب فواتير باسم ثم اسم المحل بالعربية حتى 40 حرفاً."
    return "calculator", "حاسبة فواتير" + (" "+shop if shop else "") + " | الكمية | السعر بالسنت | x*y"


def page(shop, wasm):
    return HTML.replace("@shop", shop or "فاتورة مبيعات").replace("@code", base64.b64encode(wasm).decode())


HTML = """<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>فاتورة • @shop</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#edf2f5;color:#14334b;font:16px system-ui}
main{max-width:760px;background:white;margin:4vh auto;padding:clamp(14px,4vw,40px);border-top:6px solid #087365}
header,footer,nav{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
h1{margin:6px 0 20px;overflow-wrap:anywhere}label{display:block;font-size:14px;min-width:0}
input,button{font:inherit;padding:10px;border-radius:6px;border:1px solid #a3b7c5;background:white;color:inherit}
input{display:block;width:100%;margin-top:4px}button{cursor:pointer}button:disabled{opacity:.45}
article{display:grid;grid-template-columns:2fr 1fr 1fr;gap:10px;border-bottom:1px solid #ccd8df;padding:16px 0}
article output{grid-column:span 2;align-self:center}footer{background:#14334b;color:white;padding:16px;margin:24px 0;font-size:21px}
#print{background:#087365;color:white}small{color:#4e6476}b{display:none}
@media(max-width:500px){article{grid-template-columns:1fr 1fr}article label:first-child{grid-column:span 2}article output{grid-column:span 1}}
@media print{main.invalid>*{display:none}main.invalid:before{content:"أكمل بيانات الفاتورة قبل الطباعة"}nav,button,small,input{display:none}b{display:block;overflow-wrap:anywhere}main{margin:0;padding:8px}
footer{color:black;background:white;border:1px solid}article{break-inside:avoid}}
</style><main class="invalid"><header><span>فاتورة مبيعات</span><time></time></header><h1>@shop</h1>
<label>اسم العميل (اختياري)<input maxlength="60"><b></b></label>
<section></section>
<template><article>
<label>الصنف<input required maxlength="60"><b></b></label>
<label>الكمية<input inputmode="numeric" value="1" maxlength="5"><b></b></label>
<label>سعر الوحدة<input inputmode="decimal" placeholder="0.00" maxlength="10"><b></b></label>
<output></output><button>حذف</button></article></template>
<footer>الإجمالي <output aria-live="polite" id="total">…</output></footer>
<nav><button id="add" disabled>+ إضافة صنف</button><button id="print" disabled>طباعة أو حفظ PDF</button></nav>
<p><small>أدخل الكمية عدداً صحيحاً والسعر بمنزلتين عشريتين كحد أقصى. لا تُحفظ البيانات عند الإغلاق.</small></p></main>
<script>
const $=s=>document.querySelector(s), rows=$('section'), total=$('#total');
$('time').textContent=new Date().toLocaleDateString('ar');
const digits=s=>s.trim().replace(/[٠-٩]/g,d=>String(d.charCodeAt(0)-1632)).replace('٫','.');
const money=n=>Math.floor(n/100)+'.'+String(n%100).padStart(2,'0');
WebAssembly.instantiate(Uint8Array.from(atob('@code'),c=>c.charCodeAt(0)),{}).then(({instance})=>{
 function update(){
  let sum=0, valid=rows.childElementCount>0;
  for(const field of document.querySelectorAll('input'))field.nextElementSibling.textContent=field.value;
  for(const row of rows.children){
   const [item,count,price]=row.querySelectorAll('input'), q=digits(count.value), p=digits(price.value);
   const ok=item.value.trim() && /^[1-9][0-9]{0,4}$/.test(q) && /^[0-9]{1,7}([.][0-9]{1,2})?$/.test(p);
   const [whole,frac='']=p.split('.');
   const value=ok?instance.exports.calculate(Number(q),Number(whole)*100+Number(frac.padEnd(2,'0'))):0;
   sum+=value; if(!ok)valid=false;
   row.querySelector('output').textContent=ok?money(value):'أكمل بيانات الصنف';
  }
  document.querySelector("main").classList.toggle("invalid",!valid);
  total.textContent=valid?money(sum):'—';
  $('#print').disabled=!valid; $('#add').disabled=rows.childElementCount>=50;
 }
 function add(){
  const row=$('template').content.firstElementChild.cloneNode(true);
  row.querySelector('button').onclick=()=>{row.remove();update()};
  rows.append(row);update();row.querySelector('input').focus();
 }
 $('#add').onclick=add; $('#print').onclick=()=>window.print(); document.oninput=update;add();
}).catch(()=>total.textContent='تعذر تشغيل الحاسبة');
</script></html>"""
