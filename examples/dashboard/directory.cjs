const { profiles, registerKey } = require("./directory.js");
const { records, actor, change } = JSON.parse(require("node:fs").readFileSync(0, "utf8"));
(async () => {
  const added = change ? await registerKey(records, actor, change) : null;
  if (added) records.push(added);
  return { added, people: profiles(records, actor) };
})().then(
  (result) => console.log(JSON.stringify(result)),
  (error) => console.log(JSON.stringify({ error: error.message })),
);
