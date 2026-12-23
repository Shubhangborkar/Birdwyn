import core from "@bubblewrap/core";
import fs from "fs";
const { TwaManifest, TwaGenerator, ConsoleLog } = core;
const m = new TwaManifest(JSON.parse(fs.readFileSync("twa-manifest.json", "utf8")));
const v = m.validate(); if (v) { console.error("invalid:", v); process.exit(1); }
await new TwaGenerator().createTwaProject(process.cwd() + "/project", m, new ConsoleLog("gen"));
fs.copyFileSync("twa-manifest.json", "project/twa-manifest.json");
console.log("generated");
