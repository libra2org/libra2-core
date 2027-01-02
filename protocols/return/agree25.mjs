// Answers a whole vector file with calc.mjs: one JSON request per line in, one canonical answer per line out.
import { readFileSync } from "node:fs";
import { answer } from "./calc.mjs";
for (const line of readFileSync(0, "utf8").split("\n")) if (line) process.stdout.write(answer(JSON.parse(line)) + "\n");
