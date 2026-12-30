// Run inside an admitted operator directory. No economic key access.
import { ask, c } from "./link.mjs";
import assert from "node:assert/strict";
const [name, method = "link.negotiate", json = "{}"] = process.argv.slice(2);
assert(Object.hasOwn(c.peers, name) && json.length < 4096);
const response = await ask(name, method, JSON.parse(json));
if (!response) throw Error("unavailable or denied");
console.log(JSON.stringify(response));
