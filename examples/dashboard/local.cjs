const { transition, applyEvent } = require("./actions.js");
const { run, events, change, context } = JSON.parse(require("fs").readFileSync(0, "utf8"));
try {
  for (const event of events) applyEvent(run, event);
  const event = change ? transition(run, change, context) : null;
  console.log(JSON.stringify({ run, event }));
} catch (e) {
  console.log(JSON.stringify({ error: e.message }));
}
