"""Regenerate the wire descriptor independently of the language generators."""
from pathlib import Path
import re
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1] / "protos"
generated = (root / "rust/src/pb/libra2.txnstream.v1.rs").read_text()
descriptor = generated.split("FILE_DESCRIPTOR_SET", 1)[1].split("];", 1)[0]
rust = bytes(int(v, 16) for v in re.findall(r"0x(..)", descriptor))


def canonical(raw):
    text = subprocess.check_output(
        ["protoc", "--decode=google.protobuf.FileDescriptorSet",
         "google/protobuf/descriptor.proto"], input=raw,
    ).decode()
    # Buf adds file-level package names for Java, Ruby, PHP, ObjC and C#.
    # Preserve fields, tags, types, method cardinalities and service names.
    text = text.split("  source_code_info {", 1)[0]
    return re.sub(r"\n  options \{[^{}]+\}\n", "\n", text)


with tempfile.TemporaryDirectory() as tmp:
    output = Path(tmp) / "generated.pb"
    subprocess.run(
        ["protoc", "-I", str(root / "proto"), "--include_source_info",
         "--include_imports", "--descriptor_set_out=" + str(output),
         "libra2/txnstream/v1/txnstream.proto"], check=True,
    )
    if canonical(rust) != canonical(output.read_bytes()):
        raise SystemExit("Stale TxnStream ABI")
    print("TxnStream wire descriptor matches the checked-in Rust client and service")
