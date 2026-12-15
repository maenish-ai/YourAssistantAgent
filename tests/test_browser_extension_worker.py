"""Exercise the shipped worker with mocked Chrome APIs, without a real account."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

NODE = shutil.which("node")
WORKER = Path(__file__).resolve().parents[1] / "browser_extension" / "background.js"
pytestmark = pytest.mark.skipif(NODE is None, reason="Node is needed for browser worker tests")

HARNESS = r"""
const fs = require('fs');
const vm = require('vm');
const assert = require('assert/strict');
const source = fs.readFileSync(process.argv[1], 'utf8');
const flush = async () => { for (let i=0; i<30; i++) await Promise.resolve(); };
function makeWorker(overrides={}) {
  const handlers = {};
  const events = name => ({addListener: callback => {handlers[name] = callback;}});
  const requests = [];
  const closed = [];
  const alarms = [];
  const context = {
    URL, Map, Set, Promise, Error, Number, String, Date,
    navigator: {userAgent: 'test-browser'},
    setInterval: () => 1,
    setTimeout: callback => { callback(); return 1; },
    location: {href: 'https://www.facebook.com/'},
    document: {querySelector: () => null},
    chrome: {
      storage: {
        local: {
          get: async key => ({bridgeToken: 'A'.repeat(43)}),
          set: async () => {},
          remove: async () => {},
        },
      },
      tabs: {
        query: async () => [{id:1}],
        create: async ({url}) => ({id:5, url}),
        get: async () => ({id:5, status:'complete'}),
        remove: async id => {closed.push(id);},
      },
      scripting: {executeScript: async ({func, args=[]}) => [{result: await func(...args)}]},
      alarms: {create: async (...args) => {alarms.push(args);}, onAlarm: events('alarm')},
      runtime: {onStartup: events('startup'), onInstalled: events('installed')},
      action: {onClicked: events('click')},
    },
    fetch: async (url, options) => {
      requests.push({url, options});
      return {ok:true, json:async () => ({command:null})};
    },
  };
  Object.assign(context, overrides);
  vm.createContext(context);
  vm.runInContext(source, context);
  return {context, handlers, requests, closed, alarms};
}
"""


def run_worker(script):
    result = subprocess.run(
        [NODE, "-e", HARNESS + "\n(async () => {\n" + script +
         "\n})().catch(error => { console.error(error); process.exitCode=1; });", str(WORKER)],
        capture_output=True, text=True, timeout=15,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_alarm_resumes_polling_after_worker_timers_are_gone():
    manifest = json.loads((WORKER.parent / "manifest.json").read_text())
    assert "alarms" in manifest["permissions"]
    assert "storage" in manifest["permissions"]
    assert manifest["options_page"] == "options.html"
    assert (WORKER.parent / manifest["options_page"]).is_file()
    run_worker(r"""
const worker = makeWorker();
await flush();
assert.equal(worker.alarms[0][0], 'yaa-browser-bridge');
assert.ok(worker.handlers.startup && worker.handlers.installed && worker.handlers.click);
worker.requests.length = 0;
worker.handlers.alarm({name:'unrelated'});
await flush();
assert.equal(worker.requests.length, 0);
worker.handlers.alarm({name:'yaa-browser-bridge'});
await flush();
assert.ok(worker.requests.some(r => r.url.endsWith('/hello')));
assert.ok(worker.requests.some(r => r.url.endsWith('/next-command')));
for (const request of worker.requests) {
  assert.equal(request.options.headers['X-YAA-Token'], 'A'.repeat(43));
  assert.equal(request.options.headers['X-YAA-Bridge'], undefined);
}
""")


def test_poll_serializes_commands_and_retries_results_without_reexecuting():
    run_worker(r"""
const worker = makeWorker();
await flush();
let commands = 0, opens = 0, acks = 0;
let release;
worker.context.chrome.tabs.create = async () => {
  opens++;
  await new Promise(resolve => {release = resolve;});
  return {id:9, url:'https://example.com'};
};
worker.context.fetch = async (url) => {
  if (url.endsWith('/next-command')) {
    commands++;
    return {ok:true, json:async () => ({command:commands === 1 ? {
      id:'once', action:'open_url', arguments:{url:'https://example.com'}
    } : null})};
  }
  if (url.endsWith('/command-result')) return {ok:++acks > 1};
  return {ok:true};
};
const first = worker.context.poll();
await flush();
await worker.context.poll();
assert.equal(commands, 1);
assert.equal(opens, 1);
release();
await first;
await worker.context.poll();
assert.equal(acks, 2);
assert.equal(opens, 1);
""")


def test_expired_command_is_reported_without_opening_a_page():
    run_worker(r"""
const worker = makeWorker();
await flush();
let result;
worker.context.chrome.tabs.create = async () => {throw new Error('must not execute');};
worker.context.fetch = async (url, options) => {
  if (url.endsWith('/next-command')) return {ok:true, json:async () => ({command:{
    id:'expired', action:'open_url', arguments:{url:'https://example.com'}, expires_at:1
  }})};
  if (url.endsWith('/command-result')) result = JSON.parse(options.body).result;
  return {ok:true};
};
await worker.context.poll();
assert.equal(result.error, 'command_expired');
""")


def test_session_check_requires_positive_evidence_and_closes_temporary_tabs():
    run_worker(r"""
const worker = makeWorker();
await flush();
for (const [url, hasLogin, expected] of [
  ['https://www.facebook.com/', false, 'unknown'],
  ['https://www.facebook.com/login.php', false, 'not_connected'],
  ['https://www.facebook.com/me', true, 'not_connected'],
  ['https://www.facebook.com/checkpoint/123', false, 'checkpoint'],
  ['https://www.facebook.com/profile.php?id=123', false, 'unknown'],
  ['https://www.facebook.com/test.profile', false, 'unknown'],
  ['https://other.example/profile', false, 'unknown'],
]) {
  worker.context.location.href = url;
  worker.context.document.querySelector = selector => hasLogin && selector.includes("input[") ? {} : null;
  const result = await worker.context.execute({action:'facebook_session'});
  assert.equal(result.status, expected, url);
  assert.equal(result.ok, expected !== 'unknown');
}
assert.equal(worker.closed.length, 7);
worker.context.location.href = 'https://www.facebook.com/test.profile';
worker.context.document.querySelector = selector => selector.includes('[role=') ? {} : null;
assert.equal((await worker.context.facebookSession()).status, 'connected');
""")


def test_page_load_timeout_does_not_run_script_and_always_closes_tab():
    run_worker(r"""
const worker = makeWorker();
await flush();
let clock = 0;
worker.context.Date = {now: () => {clock += 5000; return clock;}};
worker.context.chrome.tabs.get = async () => ({status:'loading'});
let scripts = 0;
worker.context.chrome.scripting.executeScript = async () => {scripts++; return [];};
await assert.rejects(worker.context.facebookSession(), /finish loading/);
assert.equal(scripts, 0);
assert.deepEqual(worker.closed, [5]);
""")


def test_facebook_page_search_reuses_tab_and_checks_result_before_navigation():
    run_worker(r"""
const updates = [];
const target = 'https://www.facebook.com/arbor.club';
const worker = makeWorker();
await flush();
worker.context.chrome.tabs.update = async (id, {url}) => {
  assert.equal(id, 1);
  updates.push(url);
  worker.context.location.href = url;
};
worker.context.chrome.tabs.create = async () => { throw Error('unexpected new tab'); };
worker.context.chrome.tabs.get = async id => ({id, status:'complete', url:worker.context.location.href});
worker.context.document.querySelectorAll = () => [
  {innerText:'نادي الأشجار', href:target, getClientRects:() => [1]},
  {innerText:'نادي الأشجار', href:'https://www.facebook.com/profile.php?id=42', getClientRects:() => [1]},
  {innerText:'نادي الأشجار', href:'https://example.com/', getClientRects:() => [1]},
];
const found = await worker.context.facebookPageResults('نادي الأشجار');
assert.equal(found.matches.length, 1);
assert.equal(found.matches[0].url, target);
assert.equal(updates.length, 1);
const opened = await worker.context.openFacebookPageResult({
  tabId:found.tabId, query:found.query, ...found.matches[0],
});
assert.equal(opened.url, target);
assert.equal(updates.length, 2);
const stale = await worker.context.openFacebookPageResult({
  tabId:found.tabId, query:found.query, ...found.matches[0],
});
assert.equal(stale.ok, false);
assert.equal(updates.length, 2);
""")


DRAFT_SETUP = r"""
const worker = makeWorker();
await flush();
const ctx = worker.context;
ctx.setTimeout = () => 1;
ctx.addEventListener = () => {};
ctx.removeEventListener = () => {};
const url = 'https://chatgpt.com/c/example';
ctx.location = {origin:'https://chatgpt.com',href:url};
let tabId = 1, writes = 0, focus = true;
let docId = 'document-A';
const listeners = {};
const editor = {
  tagName:'TEXTAREA', value:'قبل ', selectionStart:5, selectionEnd:5,
  addEventListener: (key, f) => {listeners[key] = f;},
  removeEventListener: (key, f) => {if (listeners[key] === f) delete listeners[key];},
};
editor.selectionStart = editor.selectionEnd = editor.value.length;
ctx.chrome.tabs.query = async () => [{id:tabId, url:ctx.location.href}];
ctx.chrome.scripting.executeScript = async ({func, target, world, args}) => {
  assert.equal(world, 'ISOLATED');
  assert.equal(target.tabId, tabId);
  if (target.documentIds) {
    if (target.documentIds[0] !== docId) return [];
  } else {
    assert.equal(target.frameIds[0], 0);
    assert.equal(JSON.stringify(args).includes('نص عربي'), false);
  }
  return [{result:func(...args), documentId:docId, frameId:0}];
};
ctx.document = {
  activeElement:editor, hasFocus:()=>focus, querySelector:()=>editor,
  execCommand:(command, unused, text)=>{
    assert.equal(command, 'insertText');
    writes++;
    if (editor.tagName === 'TEXTAREA') editor.value += text;
    else editor.innerText += text;
    return true;
  },
};
const nonce = 'b'.repeat(32);
const prepare = () => ctx.execute({action:'prepare_chatgpt_draft',
  arguments:{nonce}, expires_at:Date.now()/1000+4});
const apply = (key=nonce, expires=Date.now()/1000+4) => ctx.execute({action:'apply_chatgpt_draft',
  arguments:{nonce:key,text:'نص عربي'}, expires_at:expires});
"""


def test_chatgpt_draft_checks_active_editor_and_does_not_submit():
    run_worker(DRAFT_SETUP + r"""
assert.equal((await apply()).ok,false);
const ready = await prepare();
assert.equal(ready.nonce, nonce);
assert.equal(JSON.stringify(ready).includes('قبل'),false);
assert.equal((await apply()).ok,true);
assert.equal((await apply()).ok,false);
assert.equal(editor.value,'قبل نص عربي');
assert.equal(writes,1);
ctx.document.activeElement = {};
assert.equal((await prepare()).error, 'editor_not_focused');
ctx.document.activeElement = editor;
editor.tagName = 'DIV';
editor.innerText = 'قبل ';
editor.contains = node => node === editor;
ctx.document.getSelection = () => ({isCollapsed:true,anchorNode:editor,anchorOffset:0});
assert.equal((await prepare()).ok,true);
assert.equal((await apply()).ok,true);
assert.equal(editor.innerText, 'قبل نص عربي');
assert.equal(writes,2);
await assert.rejects(ctx.execute({action:'insert_chatgpt_draft',arguments:{text:'legacy'}}));
""")


@pytest.mark.parametrize('change', [
    'tabId = 2', "docId = 'document-B'", "ctx.location.href += '/new'",
    'focus = false', 'listeners.blur()', 'listeners.input()', 'editor.readOnly = true',
    'editor.selectionStart = 0', "editor.value = 'changed'", 'ctx.document.activeElement = {}',
    'ctx.document.querySelector = () => ({})',
])
def test_reviewed_draft_rejects_target_changes(change):
    run_worker(DRAFT_SETUP + """
assert.equal((await prepare()).ok,true);
""" + change + """
assert.equal((await apply()).ok,false);
assert.equal(writes,0);
""")


def test_draft_is_single_attempt_and_never_infers_success_from_existing_text():
    run_worker(DRAFT_SETUP + r"""
assert.equal((await prepare()).ok,true);
assert.equal((await apply('a'.repeat(32))).ok,false);
assert.equal((await apply()).ok,false);
assert.equal((await prepare()).ok,true);
assert.equal((await apply(nonce,Date.now()/1000-1)).error,'draft_expired');
assert.equal(writes,0);
editor.value = 'نص عربي';
editor.selectionStart = editor.selectionEnd = editor.value.length;
ctx.document.execCommand = () => {editor.value += 'other';return true;};
assert.equal((await prepare()).ok,true);
assert.equal((await apply()).ok,false);
""")


def test_navigation_requires_a_web_address_without_embedded_credentials():
    run_worker(r"""
const worker = makeWorker();
await flush();
const calls = [];
worker.context.chrome.tabs.create = async options => {calls.push(options.url); return {id:2, url:options.url};};
for (const url of ['', 'example.test', 'file:///test.txt', 'about:blank', 'https://owner:secret@example.test/']) {
  const result = await worker.context.execute({action:'open_url', arguments:{url}});
  assert.equal(result.ok, false);
  assert.equal(result.error, 'invalid_navigation_url');
}
assert.deepEqual(calls, []);
const opened = await worker.context.execute({action:'open_url', arguments:{url:' https://example.test/path?q=1#section '}});
assert.equal(opened.url, 'https://example.test/path?q=1#section');
assert.deepEqual(calls, ['https://example.test/path?q=1#section']);
""")


def test_empty_browser_action_targets_do_not_access_the_active_tab():
    run_worker(r"""
const worker = makeWorker();
await flush();
worker.context.chrome.tabs.query = async () => {throw new Error('must not query the active tab');};
for (const [action, arguments, error] of [
  ['click_text', {}, 'click_target_required'],
  ['click_text', {text:' \n '}, 'click_target_required'],
  ['click_selector', {selector:' '}, 'selector_required'],
  ['type_selector', {selector:null, value:'draft'}, 'selector_required'],
]) {
  const result = await worker.context.execute({action, arguments});
  assert.equal(result.ok, false);
  assert.equal(result.error, error);
}
""")


@pytest.mark.parametrize("phase", ["fetch", "execute", "retry"])
def test_pairing_change_invalidates_stale_commands_and_results(phase):
    run_worker("const phase = " + json.dumps(phase) + ";\n" + r"""
const worker = makeWorker();
await flush();
let bridgeToken = 'A'.repeat(43);
let requests = 0, opened = 0;
const delivered = [];
worker.context.chrome.storage.local.get = async () => ({bridgeToken});
worker.context.chrome.tabs.create = async ({url}) => {
  opened++;
  if (phase === 'execute') bridgeToken = 'B'.repeat(43);
  return {id:9, url};
};
worker.context.fetch = async (url, options) => {
  if (url.endsWith('/next-command')) {
    requests++;
    if (phase === 'fetch') bridgeToken = 'B'.repeat(43);
    return {ok:true, json:async () => ({command:requests === 1 ? {
      id:'old', action:'open_url', arguments:{url:'https://example.com'}
    } : null})};
  }
  delivered.push(options.headers['X-YAA-Token']);
  bridgeToken = 'B'.repeat(43);
  return {ok:false, status:503};
};
await worker.context.poll();
await worker.context.poll();
assert.equal(requests, 2);
assert.equal(opened, phase === 'fetch' ? 0 : 1);
assert.deepEqual(delivered, phase === 'retry' ? ['A'.repeat(43)] : []);
bridgeToken = '';
await worker.context.poll();
await worker.context.hello();
assert.equal(requests, 2);
assert.deepEqual(delivered, phase === 'retry' ? ['A'.repeat(43)] : []);
""")


@pytest.mark.parametrize("status", [400, 413])
def test_permanent_result_rejection_does_not_block_future_commands(status):
    run_worker("const status = " + str(status) + ";\n" + r"""
const worker = makeWorker();
await flush();
let requests = 0, opened = 0;
const delivered = [];
worker.context.chrome.tabs.create = async ({url}) => {opened++; return {id:9, url};};
worker.context.fetch = async (url, options) => {
  if (url.endsWith('/next-command')) {
    requests++;
    return {ok:true, json:async () => ({command:requests === 1 ? {
      id:'once', action:'open_url', arguments:{url:'https://example.com'}
    } : null})};
  }
  delivered.push(JSON.parse(options.body));
  return {ok:false, status:delivered.length === 2 ? 503 : status};
};
for (let i=0; i<3; i++) await worker.context.poll();
assert.equal(opened, 1);
assert.equal(requests, 2);
assert.equal(delivered.length, 3);
assert.deepEqual(delivered[1], {id:'once', result:{
  ok:false, error:status === 413 ? 'result_too_large' : 'invalid_result'
}});
assert.deepEqual(delivered[2], delivered[1]);
""")
