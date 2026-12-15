"""Pair a dedicated mutual TLS client with a verified server certificate offline."""

# SPDX-License-Identifier: Apache-2.0
import base64
import hashlib
import json
import os
import secrets
import ssl
import subprocess
import sys
from pathlib import Path


def openssl(*args, data=None):
    return subprocess.run(["openssl", *args], input=data, capture_output=True, check=True).stdout


def pair(folder, certificate):
    os.umask(0o077)
    folder.mkdir(mode=0o700)
    client = folder / "transport"
    client.mkdir(mode=0o700)
    server = client / "server.crt"
    server.write_text(ssl.DER_cert_to_PEM_cert(certificate), encoding="ascii")
    openssl("x509", "-in", server, "-checkend", "600", "-noout")
    key = client / "client.key"
    cert = client / "client.crt"
    openssl(
        "req",
        "-new",
        "-x509",
        "-newkey",
        "ec",
        "-pkeyopt",
        "ec_paramgen_curve:P-256",
        "-nodes",
        "-keyout",
        key,
        "-out",
        cert,
        "-subj",
        "/CN=study-client",
        "-days",
        "90",
        "-addext",
        "basicConstraints=critical,CA:FALSE",
        "-addext",
        "keyUsage=critical,digitalSignature",
        "-addext",
        "extendedKeyUsage=clientAuth",
    )
    # Store the one-time handoff separately from the client credential.
    # Transfer it to a password manager before removing the handoff file.
    owner = secrets.token_hex(32)
    (folder / "owner-once").write_text(owner, encoding="ascii")
    sealed = openssl(
        "pkeyutl",
        "-encrypt",
        "-certin",
        "-inkey",
        server,
        "-pkeyopt",
        "rsa_padding_mode:oaep",
        "-pkeyopt",
        "rsa_oaep_md:sha256",
        "-pkeyopt",
        "rsa_mgf1_md:sha256",
        data=hashlib.sha256(owner.encode()).digest(),
    )
    public = openssl("x509", "-in", cert, "-outform", "DER")
    return dict(
        LC_CLIENT_CERT=base64.b64encode(public).decode(), LC_OWNER_BOX=base64.b64encode(sealed).decode()
    )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(
            "Supply a new private directory and the server certificate (base64 DER) on stdin."
        )
    dest = Path(sys.argv[1])
    result = pair(dest, base64.b64decode(sys.stdin.readline().strip(), validate=True))
    (dest / "deployment.json").write_text(json.dumps(result), encoding="ascii")
    print("Pairing saved. Only deployment.json is for the service.")
