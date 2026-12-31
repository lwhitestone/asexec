import fs from "node:fs";
const read = (name) => fs.readFileSync(name, "utf8");
const file =
  read("actions.js") +
  "\n" +
  read("directory.js") +
  "\nconst seed=" +
  read("registers.json") +
  ";\nconst html=" +
  JSON.stringify(read("dashboard.html")) +
  ";\n" +
  "const machineKey=" +
  JSON.stringify(JSON.parse(read("machine.pub")).public_key) +
  ";\n" +
  read("worker.mjs");
fs.mkdirSync("dist/server", { recursive: true });
fs.writeFileSync("dist/server/index.js", file);
