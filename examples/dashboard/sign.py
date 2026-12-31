"""Offline Ed25519 signer for an explicitly reviewed dashboard request."""

import argparse
import json
from pathlib import Path

from asexec import keys
from examples.google_docs_demo.policy import require
from examples.google_docs_demo.records import save

from .board import PURPOSE, message, timestamp


def sign(payload, key, decision):
    request = json.loads(payload)
    require(
        request["domain"] == PURPOSE
        and json.dumps(request, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        == payload,
        "Invalid dashboard packet.",
    )
    private, public = keys.load_signing_key(str(key))
    require(keys.derive_keyid(public) == request["keyid"], "Wrong signing key.")
    signed_at = timestamp()
    return dict(
        signedAt=signed_at,
        id=request["promise"]["id"],
        name=request["signer"],
        kind=request["kind"],
        decision=decision,
        signature=keys.sign(private, message(payload, decision, signed_at)).hex(),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path)
    parser.add_argument("--key", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    payload = json.loads(args.packet.read_text())["payload"]
    print(json.dumps(json.loads(payload), indent=2, ensure_ascii=True))
    choice = input(
        "Check signer, document, version, action and evidence. Type approve or decline: "
    )
    result = sign(payload, args.key, choice)
    save(args.out, result, immutable=True)


if __name__ == "__main__":
    main()
