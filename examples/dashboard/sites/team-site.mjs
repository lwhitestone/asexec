// Produce a storage-only Worker in a fresh private ChatGPT Site checkout.
// Only the public portion of the machine key is included.
import fs from "node:fs";
import path from "node:path";

const [keyFile, checkout] = process.argv.slice(2);
const key = JSON.parse(fs.readFileSync(keyFile, "utf8"));
if (key.alg !== "ed25519" || !/^[0-9a-f]{64}$/.test(key.public_key) || "private_key" in key)
  throw Error("Supply the machine .pub file.");
const worker = fs.readFileSync(new URL("worker.mjs", import.meta.url), "utf8");
const server = path.join(checkout, "dist/server");
const schema = path.join(checkout, "schema.ts");
const entry = path.join(server, "index.js");
if ([schema, entry].some((file) => fs.existsSync(file)))
  throw Error("Use a fresh staging directory. Review before copying to your private Site.");
fs.mkdirSync(server, { recursive: true });
fs.writeFileSync(
  schema,
  'import { sqliteTable, text } from "drizzle-orm/sqlite-core";\n' +
    'export const sync = sqliteTable("workflow_sync", {\n' +
    '  id: text("id").primaryKey(), value: text("value").notNull()\n});\n',
  { flag: "wx" },
);
fs.writeFileSync(
  entry,
  'const storageOnly = true;\nconst machineKey = "' + key.public_key + '";\n' + worker,
  { flag: "wx" },
);
