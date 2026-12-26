/**
 * Builds the distributable plugin UI SDK.
 *
 * Outputs (all self-contained, no runtime dependency on the desktop app):
 *   dist/index.js       ESM runtime bundle
 *   dist/index.d.ts     type declarations
 *   dist/contract.json  machine-readable control/RPC/slot contract
 *   dist/backend/       backend developer kit (pluginapi.pyi, guide, example)
 *
 * esbuild is resolved from this repo's desktop install; set ENCRE_ESBUILD to
 * point at another binary when building the SDK standalone.
 */
import { createRequire } from "node:module";
import { execFileSync } from "node:child_process";
import { chmodSync, copyFileSync, cpSync, existsSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "..");
const dist = resolve(here, "dist");
mkdirSync(dist, { recursive: true });

// The renderer contract is canonical.  Copy it in before compiling so the
// distributed SDK can never advertise a class/RPC/slot the host does not have.
copyFileSync(
  resolve(root, "desktop/renderer/src/plugin_sdk/contract.ts"),
  resolve(here, "src/contract.ts"),
);

function loadEsbuild() {
  const candidates = [
    process.env.ENCRE_ESBUILD,
    resolve(root, "desktop/node_modules/esbuild"),
    resolve(root, "node_modules/esbuild"),
    "esbuild",
  ].filter(Boolean);
  for (const candidate of candidates) {
    try {
      return createRequire(import.meta.url)(candidate);
    } catch {
      // Try the next candidate.
    }
  }
  throw new Error("esbuild not found; run `npm install` in desktop/ or set ENCRE_ESBUILD");
}

const esbuild = loadEsbuild();

await esbuild.build({
  entryPoints: [resolve(here, "src/index.ts")],
  outfile: resolve(dist, "index.js"),
  bundle: true,
  format: "esm",
  platform: "browser",
  target: ["es2020"],
  legalComments: "none",
});

// Standalone validator bundle consumed by `check.mjs` (Node, no DOM access).
await esbuild.build({
  entryPoints: [resolve(here, "src/validate.ts")],
  outfile: resolve(dist, "validate.js"),
  bundle: true,
  format: "esm",
  platform: "neutral",
  target: ["es2020"],
  legalComments: "none",
});
// Compile-time checker CLI ships next to the bundled SDK.
copyFileSync(resolve(here, "check.mjs"), resolve(dist, "check.mjs"));
try {
  chmodSync(resolve(dist, "check.mjs"), 0o755);
} catch {
  // Executable bit is best-effort on Windows filesystems.
}

// Contract JSON is generated from the same TypeScript contract the renderer
// compiles against, so the SDK cannot drift from the host's alias/RPC tables.
const contractCjs = resolve(dist, ".contract.cjs");
await esbuild.build({
  entryPoints: [resolve(here, "src/contract.ts")],
  outfile: contractCjs,
  bundle: true,
  format: "cjs",
  platform: "node",
  target: ["node18"],
  legalComments: "none",
});
const requireCjs = createRequire(import.meta.url);
const contract = requireCjs(contractCjs);
const json = {
  sdk_version: contract.PLUGIN_SDK_VERSION,
  contract_version: contract.PLUGIN_UI_CONTRACT_VERSION,
  classes: contract.EA_UI_CLASS_MAP,
  modules: contract.EA_UI_MODULE_NAMES,
  rpc: contract.EA_UI_RPC_NAMES,
  iframe_rpc: contract.EA_UI_IFRAME_RPC_ALLOWLIST,
  slots: contract.PLUGIN_SLOTS,
  contribution_kinds: contract.PLUGIN_CONTRIBUTION_KINDS,
};
writeFileSync(resolve(dist, "contract.json"), JSON.stringify(json, null, 2) + "\n", "utf8");
rmSync(contractCjs, { force: true });

function resolveTsc() {
  const requireFromHere = createRequire(import.meta.url);
  const candidates = [
    process.env.ENCRE_TSC,
    resolve(root, "desktop/node_modules/typescript/bin/tsc"),
    resolve(root, "node_modules/typescript/bin/tsc"),
  ].filter(Boolean);
  for (const candidate of candidates) {
    if (existsSync(candidate)) {
      return candidate;
    }
  }
  try {
    return requireFromHere.resolve("typescript/bin/tsc");
  } catch {
    throw new Error("typescript tsc not found; run `npm install` in desktop/ or set ENCRE_TSC");
  }
}

const tsc = resolveTsc();
for (const entry of readdirSync(dist)) {
  if (entry === "src" || entry.endsWith(".d.ts")) {
    rmSync(resolve(dist, entry), { recursive: true, force: true });
  }
}
execFileSync(process.execPath, [tsc, "-p", resolve(here, "tsconfig.json")], { stdio: "inherit" });
copyFileSync(resolve(here, "README.md"), resolve(dist, "README.md"));

// Backend developer kit (frozen-API stubs + guide + example) rides along so
// `encre-plugin init --kind backend` scaffolds from the same distribution.
rmSync(resolve(dist, "backend"), { recursive: true, force: true });
// Bytecode caches are local build residue, never part of the distributed kit.
cpSync(resolve(here, "backend"), resolve(dist, "backend"), {
  recursive: true,
  filter: (src) => !src.split(/[\\/]/).includes("__pycache__") && !src.endsWith(".pyc"),
});

const pkg = JSON.parse(readFileSync(resolve(here, "package.json"), "utf8"));
writeFileSync(resolve(dist, "package.json"), JSON.stringify(pkg, null, 2) + "\n", "utf8");

// Drift guard: the CLI ships a snapshot of this dist (sdk_dist).  A stale
// snapshot means `encre-plugin build` validates plugin code against an
// outdated contract, so fail loudly when the two disagree.
const cliDist = resolve(root, "cli/ea_plugin_cli/sdk_dist");
const cliContract = resolve(cliDist, "contract.json");
const fresh = readFileSync(resolve(dist, "contract.json"));
if (!existsSync(cliContract)) {
  console.warn("warning: cli/ea_plugin_cli/sdk_dist is missing — run `python build.py cli` to refresh it");
} else if (!fresh.equals(readFileSync(cliContract))) {
  console.warn(
    "warning: cli/ea_plugin_cli/sdk_dist/contract.json is out of date with the renderer contract —\n" +
    "  run `python build.py cli` (or copy sdk/dist over it) before publishing the CLI",
  );
}
console.log("plugin UI SDK built -> sdk/dist");
