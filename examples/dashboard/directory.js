// Fictional profiles only. These public keys have no signing authority.
const samplePeople = [
  {
    name: "Pat Example",
    title: "Chief Executive Officer",
    public_key: "b0878d74929f2bd4399a09b5ebe49232049fb74116be924bb55ecb2444894805",
    demo: true,
  },
  {
    name: "Taylor Sample",
    title: "Chief Technology Officer",
    public_key: "1aeda3360666fe818cf6c603edff2e856f0b14a80d893d9f21a946c3f18029be",
    demo: true,
  },
  {
    name: "John Example",
    title: "Experiment Lead",
    public_key: "01aa84c0bfb4d9795e6c43c72ed6f2aa3a115d397a39555975013588a772785d",
    demo: true,
  },
  {
    name: "Jane Example",
    title: "Safety Reviewer",
    public_key: "7496b546532d4929124dfcf21e144954bb73e775825e901c32a908ba2b936821",
    demo: true,
  },
  {
    name: "Alex Sample",
    title: "Infrastructure Lead",
    public_key: "9902fab319e34562694fc49049e8723758a853fe4f8d7aba9294e42a7f11b5a8",
    demo: true,
  },
  {
    name: "Chris Example",
    title: "Run Owner",
    public_key: "eb137081899a4e85bd03cd5f9f6f70bcc7bd3ddca69d23dc15894e37fb8acf80",
    demo: true,
  },
  {
    name: "Sam Sample",
    title: "Backup Run Owner",
    public_key: "458e1af562cc9c4bf318e896b65f0d696828a67f6c73fc2cd2a4fb3b356329ef",
    demo: true,
  },
  {
    name: "Jamie Example",
    title: "Epoch AI Representative",
    public_key: "97e93d1b2aa536f0011b19a6e3d3627a57cbf8322a4011d7f03cf7d132303c58",
    demo: true,
  },
  {
    name: "Jane Doe",
    title: "Safety Reviewer",
    public_key: "3d218f0219b5c57af1268faf9fcc845ed970721a9b68eb8c87c000d6f63feb67",
    demo: true,
  },
  {
    name: "John Smith",
    title: "Experiment Lead",
    public_key: "30cb2081f21d3e0e7d471723e171e3861ffbd5c54d12c2ed9d7363f539408a29",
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
