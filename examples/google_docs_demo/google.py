"""Use the signed-in local Codex Google Drive app. No tokens cross this boundary."""

import base64
import hashlib
import json
import re
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
from time import monotonic, sleep

DOC = "application/vnd.google-apps.document"
FOLDER = "application/vnd.google-apps.folder"


def identifier(value):
    if not re.fullmatch(r"[\w-]+", value, re.ASCII):
        raise ValueError("Invalid Google ID")
    return value


class UploadRequired(Exception):
    """The calling Codex session must perform the write with its Drive connector."""


class Google:
    """One short-lived stdio session, serial requests and bounded waits."""

    def __enter__(self):
        self.process = subprocess.Popen(
            ["codex", "app-server", "--stdio"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
        self.queue = Queue()
        self.counter = 0
        Thread(target=self._reader, daemon=True).start()
        try:
            self._rpc(
                "initialize",
                clientInfo={"name": "asexec", "version": "1"},
                capabilities={"experimentalApi": True},
            )
            self._send({"method": "initialized"})
            self.thread = self._rpc("thread/start", ephemeral=True, sandbox="read-only")["thread"][
                "id"
            ]
            return self
        except BaseException:
            self.__exit__()
            raise

    def __exit__(self, *exc):
        self.process.terminate()
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()

    def _reader(self):
        for line in self.process.stdout:
            self.queue.put(json.loads(line))
        self.queue.put(None)

    def _send(self, message):
        print(json.dumps(message), file=self.process.stdin, flush=True)

    def _rpc(self, method, **params):
        self.counter += 1
        self._send(dict(id=self.counter, method=method, params=params))
        deadline = monotonic() + 90
        while True:
            try:
                response = self.queue.get(timeout=max(0, deadline - monotonic()))
            except Empty:
                raise TimeoutError(f"Codex timeout during {method}") from None
            if response is None:
                raise ConnectionError("Codex app server stopped")
            if response.get("id") == self.counter and "method" not in response:
                if "error" in response:
                    raise OSError(f"Codex request failed during {method}")
                return response["result"]

    def call(self, method, **args):
        # Retry reads after a short backoff. Uncertain writes require reconciliation.
        if method in {"get_document", "get_file_metadata", "fetch", "list_folder_page", "search"}:
            deadline = monotonic() + 90
            for delay in (1, 3, 10, 30):
                try:
                    return self._invoke(method, args)
                except OSError:
                    if monotonic() + delay > deadline:
                        raise
                    sleep(delay)
        return self._invoke(method, args)

    def _invoke(self, method, args):
        result = self._rpc(
            "mcpServer/tool/call",
            threadId=self.thread,
            server="codex_apps",
            tool="google_drive." + method,
            arguments=args,
        )
        if result.get("isError") or not result.get("structuredContent"):
            raise OSError(f"Drive {method} failed")
        return result["structuredContent"]

    def private(self, file_id):
        m = self.call(
            "get_file_metadata",
            fileId=identifier(file_id),
            fields=(
                "id,name,parents,webViewLink,mimeType,permissions(type,role),shared,"
                "trashed,capabilities(canShare)"
            ),
        )
        permissions = [(p["type"], p["role"]) for p in m.get("permissions") or []]
        if m.get("trashed"):
            raise FileNotFoundError("The Drive item is in Trash")
        if m.get("shared") is not False or permissions != [("user", "owner")]:
            raise PermissionError("Owner-only access required")
        return m

    def ensure(self, parent, title, mime=FOLDER):
        identifier(parent)
        if not re.fullmatch(r"[\w .-]+", title):
            raise ValueError("Invalid demo title")

        def find():
            query = (
                f"name = '{title}' and '{parent}' in parents and trashed = false "
                f"and mimeType = '{mime}'"
            )
            files = self.call("search", special_filter_query_str=query, topn=2)["results"]
            if len(files) > 1:
                raise ValueError(f"Ambiguous Drive name {title}")
            return files[0]["id"] if files else None

        found = find()
        if not found:
            try:
                if mime == FOLDER:
                    found = self.call("create_folder", name=title, parent_folder=parent)["id"]
                else:
                    found = self.call(
                        "create_file", title=title, mime_type=mime, parent_folder_id=parent
                    )["fileId"]
            except Exception:
                found = find()
                if not found:
                    raise
        return self.private(found)

    def read(self, doc):
        return self.call("get_document", document_id=identifier(doc))

    def batch(self, doc, revision, requests):
        self.call(
            "batch_update_document",
            document_id=identifier(doc),
            requests=requests,
            write_control={"requiredRevisionId": revision},
        )

    def inventory(self, folder):
        url = self.private(folder)["url"]
        files = {}
        token = None
        while True:
            page = self.call("list_folder_page", url=url, page_size=500, page_token=token)
            for item in page["files"]:
                name = item["title"]
                if name in files or item.get("shared") is not False:
                    raise ValueError(f"Duplicate or shared file {name}")
                files[name] = {"id": item["id"], "url": item["url"]}
            token = page.get("next_page_token")
            if not token:
                return files

    def download(self, item, *, pdf=False):
        # Small JSON artifacts and PDF exports. Explicitly opt in to raw bytes.
        data = self.call(
            "fetch",
            url=item["url"],
            download_raw_file=True,
            include_base64=True,
            raw_export_mime_type="application/pdf" if pdf else None,
        )
        if data["id"] != item["id"]:
            raise ValueError("Wrong Drive file")
        return base64.b64decode(data["b64_string"], validate=True)

    def read_record(self, item, previous):
        """Only reuse previously downloaded bytes after checking the current Drive content."""
        if previous is not None:
            meta = self.call(
                "get_file_metadata",
                fileId=identifier(item["id"]),
                fields="id,sha256Checksum,trashed,shared",
            )
            if meta.get("id") != item["id"] or meta.get("trashed") or meta.get("shared"):
                raise ValueError("Wrong or unavailable Drive record")
            checksum = meta.get("sha256_checksum")
            if checksum:
                if checksum != hashlib.sha256(previous).hexdigest():
                    raise ValueError("Drive evidence changed")
                return previous
        return self.download(item)

    def download_all(self, items, *, previous=None):
        """Balance slow reads across at most three independent serial app sessions."""
        pending = Queue()
        for key in items:
            pending.put(key)

        def read(client):
            result = {}
            while True:
                try:
                    key = pending.get_nowait()
                except Empty:
                    return result
                result[key] = client.read_record(items[key], (previous or {}).get(key))

        if len(items) < 4:
            return read(self)

        with ExitStack() as stack, ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(read, stack.enter_context(Google())) for _ in range(2)]
            result = read(self)
            for job in jobs:
                result.update(job.result())
            return result

    def request_upload(self, work, folder, files):
        """Stage exactly the validated batch for the active connector, outside the key tree."""
        identifier(folder)
        for name in files:
            if not re.fullmatch(r"[\w.-]+\.json", name, re.ASCII):
                raise ValueError("Invalid artifact name")
        stage = Path(tempfile.mkdtemp(prefix="upload-", dir=work))
        requests = []
        for name, data in files.items():
            path = stage / name
            path.write_bytes(data)
            requests.append(
                dict(
                    file_uri=str(path),
                    file_name=name,
                    parent_folder_id=folder,
                    mime_type="application/json",
                )
            )
        request = stage / "requests.jsonl"
        request.write_text("".join(json.dumps(r) + "\n" for r in requests))
        raise UploadRequired(
            f"Use google_drive.upload_file once per line in {request} "
            f"({len(files)} private records). Resume to reconcile before retrying any upload."
        )

    def upload(self, folder, files):
        """The app's file_uri conversion runs in Codex tool calls, not raw JSON-RPC."""
        identifier(folder)
        with tempfile.TemporaryDirectory() as tmp:
            for name, data in files.items():
                if not re.fullmatch(r"[\w.-]+\.json", name, re.ASCII):
                    raise ValueError("Invalid artifact name")
                (Path(tmp) / name).write_bytes(data)
            prompt = (
                "Use only google_drive.upload_file to upload each listed synthetic AsExec "
                "record exactly once to the dedicated private Google Drive folder ID "
                f"{folder}. Keep each basename exactly, MIME application/json. "
                "Batch the calls in parallel in one tool turn if available. "
                "Do not read contents, share, rename, "
                "delete or retry. The caller will check the inventory and bytes. "
                "Return only failed names or OK. Absolute paths:\n"
                + "\n".join(str(Path(tmp) / n) for n in files)
            )
            result = subprocess.run(
                [
                    "codex",
                    "exec",
                    "--ephemeral",
                    "-c",
                    'model_reasoning_effort="low"',
                    "--skip-git-repo-check",
                    "--sandbox",
                    "read-only",
                    "-",
                ],
                cwd=tmp,
                input=prompt,
                text=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                timeout=360,
                check=False,
            )
            if "MCP tool call requires approval" in result.stderr:
                raise UploadRequired("Drive upload needs the calling session")
            result.check_returncode()
