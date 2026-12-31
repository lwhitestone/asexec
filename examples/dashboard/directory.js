// Fictional profiles only. These public keys have no signing authority.
const samplePeople = [
  {
    name: "Pat Example",
    title: "Chief Executive Officer",
    public_key: "cb27ccbf43e792ccdb64ff9c167c7f26c7746ee4baa602eef8983b3aa0c185f3",
    demo: true,
  },
  {
    name: "Taylor Sample",
    title: "Chief Technology Officer",
    public_key: "60a4341d19fe45205f5b973e66de4f14f1198b127dc9084d271394d118ff627d",
    demo: true,
  },
  {
    name: "John Example",
    title: "Experiment Lead",
    public_key: "152a5b7ec4b1f9b76cf9d2a78782e3efa079ccc891be3a7a4c2964cc43960a3b",
    demo: true,
  },
  {
    name: "Jane Example",
    title: "Safety Reviewer",
    public_key: "31fad96d33cdbac2a3b1bf4a908a3a1836fba215866179103041a0c25eda44d2",
    demo: true,
  },
  {
    name: "Alex Sample",
    title: "Infrastructure Lead",
    public_key: "b0bf0b0f655bf03d759a688fc97b26b985392598acf990d4e8ad6337c9a90f00",
    demo: true,
  },
  {
    name: "Chris Example",
    title: "Run Owner",
    public_key: "122a32afa55492bc97cd620dffc446962017b9c0ef7308785fc0a1368bd391b2",
    demo: true,
  },
  {
    name: "Sam Sample",
    title: "Backup Run Owner",
    public_key: "a60ac1608e0113bb11cddf3b22b4a2059692cddd8e623b38f637b95675638284",
    demo: true,
  },
  {
    name: "Jamie Example",
    title: "Epoch AI Representative",
    public_key: "318271561085811ceb588d6d52bb593a9fb1a0668687524f94482013dc2151c6",
    demo: true,
  },
  {
    name: "Jane Doe",
    title: "Safety Reviewer",
    public_key: "85346a8a7cb8b55204131bd45513c0fdc139dd1a3f8faa4c1f9bf63972cbe93b",
    demo: true,
  },
  {
    name: "John Smith",
    title: "Experiment Lead",
    public_key: "8a99e07efb1cce58a128a723d88cf5f28f2a9af36eb8372a5ed2d7ce33a8eb1a",
    demo: true,
  },
];

// Shared by the browser, local journal and private Site.
async function publicFile(hex) {
  if (typeof hex !== "string" || !/^[a-f0-9]{64}$/i.test(hex))
    throw Error("Expected a 32-byte Ed25519 public key.");
  const bytes = Uint8Array.from(hex.match(/../g), (part) => parseInt(part, 16));
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
  const keyid = "sha-256:" + Array.from(digest, (x) => x.toString(16).padStart(2, "0")).join("");
  return { version: 1, alg: "ed25519", keyid, public_key: hex.toLowerCase() };
}

async function checkPublicFile(file) {
  if (file && Object.hasOwn(file, "private_key"))
    throw Error("This contains a private key. Choose the matching .pub file.");
  if (
    !file ||
    file.version !== 1 ||
    file.alg !== "ed25519" ||
    Object.keys(file).sort().join(",") !== "alg,keyid,public_key,version"
  )
    throw Error("Choose an AsExec Ed25519 public key file (.pub).");
  const checked = await publicFile(file.public_key);
  if (file.keyid !== checked.keyid) throw Error("The key ID does not match this public key.");
  return checked;
}

function profiles(records, actor) {
  const users = new Map();
  for (const { owner, ...entry } of records) {
    const previous = users.get(owner);
    const history = previous ? [previous.current, ...previous.history] : [];
    users.set(owner, { current: entry, history, mine: owner === actor });
  }
  return [...users.values()].map(({ current, history, mine }) => ({ ...current, history, mine }));
}

async function registerKey(records, actor, input) {
  const clean = (value) => {
    if (
      typeof value !== "string" ||
      !value.trim() ||
      value.length > 100 ||
      /[\x00-\x1f\x7f]/.test(value)
    )
      throw Error("Enter your name and job title, up to 100 characters each.");
    return value.trim();
  };
  const name = clean(input.name);
  const title = clean(input.title);
  const { public_key } = await checkPublicFile(input.file);
  const current = records.findLast((r) => r.owner === actor);
  if (input.revision !== (current?.revision ?? 0))
    throw Error("Your profile changed. Refresh and try again.");
  if ([...records, ...samplePeople].some((r) => r.public_key === public_key))
    throw Error("This key is already in the directory. Choose a new public key.");
  return {
    owner: actor,
    name,
    title,
    public_key,
    at: new Date().toISOString(),
    revision: input.revision + 1,
  };
}

if (typeof module !== "undefined") module.exports = { profiles, registerKey };
