// Single prompt per process. No HTTP listener, downloads or shared chat state.
import {getLlama, LlamaChatSession} from "node-llama-cpp";
import {createReadStream} from "node:fs";
import {createHash} from "node:crypto";
import {isAbsolute} from "node:path";

const file = process.env.LOCAL_GGUF;
if (!isAbsolute(file)) throw Error("Absolute model path required");
const hash = createHash("sha256");
for await (const block of createReadStream(file)) hash.update(block);
if (hash.digest("hex") !== "d2387ca2dbfee2ffabce7120d3770dadca0b293052bc2f0e138fdc940d9bc7b5")
    throw Error("Expected Qwen3-1.7B-Q4_K_M.gguf");

let prompt = "";
process.stdin.setEncoding("utf8");
for await (const part of process.stdin) prompt += part;
const llama = await getLlama({gpu:false, build:"never"});
const model = await llama.loadModel({modelPath:file});
try {
    const context = await model.createContext({contextSize:4096, threads:3});
    const session = new LlamaChatSession({contextSequence:context.getSequence()});
    const request = JSON.parse(prompt);
    const input = request.prompt + " /no_think";
    if (model.tokenize(input).length > 3400) throw Error("Prompt too long");
    let budget = 3300 - model.tokenize(input).length;
    const turns = [];
    for (const item of request.history.slice(-4).reverse()) {
        budget -= model.tokenize(item.prompt).length + model.tokenize(item.result).length + 48;
        if (budget < 0) break;
        turns.unshift({type:"user", text:item.prompt}, {type:"model", response:[item.result]});
    }
    if (request.history.length && !turns.length) throw Error("Context too long");
    if (turns.length) session.setChatHistory(turns);
    const result = await session.prompt(input, {maxTokens:384, temperature:0});
    process.stdout.write(JSON.stringify({response:result.trim()}));
} finally {
    await model.dispose();
}
