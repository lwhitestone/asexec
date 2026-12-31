let directoryUsers = [];
const peopleSort = { key: "name", descending: false };
const peopleColumns = {
  name: "Name",
  title: "Title",
  public_key: "Public key · Ed25519",
  profile: "Profile",
};
function comparePeople(a, b) {
  const { key, descending } = peopleSort;
  const order =
    key === "public_key" ? a[key].localeCompare(b[key]) : titleOrder.compare(a[key], b[key]);
  return (descending ? -order : order) || titleOrder.compare(a.name, b.name);
}

function personLabel(name, row) {
  const signer = row?.signers.find((s) => s.name === name);
  const role = signer?.title || active?.roles?.[name];
  if (role && typeof role === "string") return name + " · " + role;
  const match = [...samplePeople, ...directoryUsers].filter((person) => person.name === name);
  return name + " · " + (match.length === 1 ? match[0].title : "Title unavailable");
}

function showPeople(users) {
  directoryUsers = users;
  const mine = users.find((person) => person.mine);
  const people = [...users, ...samplePeople].map((p) => ({
    ...p,
    profile: p.demo ? "Demo" : p.status || (p.mine ? "You" : "Uploaded"),
  }));
  main.className = "list directory";
  main.innerHTML = `
    <h1>People &amp; keys (${people.length})</h1>
    <p class="sub">Public keys for the experiment team. Uploading a key does not grant signing authority.</p>
    <div class="box">
      <div class="tools"><h2>Directory</h2><div class="actions">${search}
        ${preview ? "" : button("uploadKey", mine ? "Replace my key" : "Upload my public key", "primary")}
      </div></div>
      <div class="key-table"><table class="sortable">
        <colgroup><col style="width:21%"><col style="width:22%"><col><col style="width:110px"><col style="width:32px"></colgroup>
        <thead><tr>${sortHeaders(peopleColumns, peopleSort)}<th></th></tr></thead>
        <tbody id="body"></tbody>
      </table></div>
    </div>
    <div class="caption">Select a person to view the key ID, download their .pub file or review previous keys. Demo profiles use fictional public keys.</div>`;
  $("search").placeholder = "Find a person, title or key";
  const update = bindTable(
    (q) =>
      people
        .filter((p) => [p.name, p.title, p.public_key].join(" ").toLowerCase().includes(q))
        .sort(comparePeople)
        .map((p) => {
          const initials = p.name
            .split(/\s+/)
            .slice(0, 2)
            .map((part) => part[0])
            .join("");
          return `<tr tabindex="0" data-id="${p.public_key}">
          <td><div class="flex"><span class="portrait">${escape(initials)}</span><b class="clip">${escape(p.name)}</b></div></td>
          <td title="${escape(p.title)}">${escape(p.title)}</td>
          <td><code>${p.public_key}</code></td>
          <td>${pill(p.demo ? "neutral" : "before", p.profile)}</td>
          <td class="arrow">›</td></tr>`;
        }),
    (hex) => personProfile(people.find((p) => p.public_key === hex)),
  );
  bindSort(peopleSort, update);
  if (!preview) $("uploadKey").onclick = () => uploadPublicKey(mine);
  window.scrollTo(0, 0);
}

async function personProfile(p) {
  const file = await publicFile(p.public_key);
  panel(
    "Person details",
    `<section><h2>${escape(p.name)}</h2><p>${escape(p.title)}</p>
      ${p.demo ? pill("neutral", "Fictional profile") : sub((p.status || "Uploaded") + " · " + stamp(p.at))}
     </section>
     <section><h3>Ed25519 public key</h3><code>${p.public_key}</code>
       <h3>Key ID</h3><code>${file.keyid}</code>${p.status ? jsonBlock("Key approval history", p.reviews) : ""}<span id="copyStatus" role="status"></span>
     </section>
     ${
       p.history?.length
         ? "<section><h3>Previous keys</h3>" +
           p.history
             .map(
               (old) =>
                 `<p>${escape(old.name)} · ${escape(old.title)}</p><small>${stamp(old.at)}</small><code>${old.public_key}</code>`,
             )
             .join("") +
           "</section>"
         : ""
     }`,
    button("copyPublic", "Copy public key") +
      button("downloadPublic", "Download .pub", "primary") +
      (p.mine ? button("replaceKey", "Replace my key") : ""),
  );
  $("copyPublic").onclick = async () => {
    try {
      await navigator.clipboard.writeText(p.public_key);
      $("copyStatus").textContent = "Copied";
    } catch {
      const range = document.createRange();
      range.selectNodeContents(drawer.querySelector("code"));
      getSelection().removeAllRanges();
      getSelection().addRange(range);
      $("copyStatus").textContent = "Press Ctrl / ⌘ + C";
    }
  };
  $("downloadPublic").onclick = () => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(
      new Blob([JSON.stringify(file, null, 2)], { type: "application/json" }),
    );
    a.download = "asexec-" + file.keyid.slice(8, 20) + ".pub";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  };
  if (p.mine) $("replaceKey").onclick = () => uploadPublicKey(p);
}

function uploadPublicKey(mine) {
  panel(
    mine ? "Replace my public key" : "Upload my public key",
    `<p>Your name, title and public key are visible to everyone with dashboard access. A workspace administrator must verify the key ID before you can sign.</p>
     ${input("personName", "Full name", mine?.name)}
     ${input("personTitle", "Job title", mine?.title)}
     <label for="publicFile">AsExec public key (.pub)</label>
     <input id="publicFile" type="file" accept=".pub">
     <p class="sub">Choose the .pub file created by AsExec. Keep your private key on your device.</p>
     <div id="keyPreview"></div>
     ${mine ? '<p class="sub">The old key stays in your profile history. Replacement requires approval. The previous key stops counting in managed registers.</p>' : ""}
     <div class="alert" id="keyError" role="alert"></div>`,
    button("cancelKey", "Cancel") +
      button("save", mine ? "Replace public key" : "Save public key", "primary"),
  );
  $("cancelKey").onclick = () => drawer.close();
  const picker = $("publicFile"),
    saveButton = $("save"),
    error = $("keyError");
  saveButton.disabled = true;
  picker.onchange = async () => {
    const selected = picker.files[0];
    saveButton.disabled = true;
    error.textContent = "";
    $("keyPreview").replaceChildren();
    if (!selected) return;
    try {
      if (!/\.pub$/i.test(selected.name) || selected.size > 4096)
        throw Error("Select an AsExec .pub file under 4 KB.");
      const file = await checkPublicFile(JSON.parse(await selected.text()));
      if (selected !== picker.files[0] || !picker.isConnected) return;
      $("keyPreview").innerHTML = `<h3>Key ID</h3><code>${file.keyid}</code>`;
      saveButton.disabled = false;
      saveButton.onclick = async () => {
        if (busy || selected !== picker.files[0]) return;
        busy = true;
        picker.disabled = saveButton.disabled = true;
        try {
          const data = {
            name: $("personName").value,
            title: $("personTitle").value,
            revision: mine?.revision ?? 0,
            file,
          };
          const users = managed ? await submitKey(data) : await api(data, "/people");
          drawer.close();
          showPeople(users);
          toast("Public key saved");
        } catch (e) {
          error.textContent = e.message;
        } finally {
          busy = false;
          picker.disabled = saveButton.disabled = false;
        }
      };
    } catch (e) {
      if (selected === picker.files[0])
        error.textContent =
          e instanceof SyntaxError ? "Choose an AsExec public key in JSON format." : e.message;
    }
  };
  $("personName").focus();
}
