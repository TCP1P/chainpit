"""Adapt Rust's cdylib export table to the pallet-contracts ABI."""

from io import BytesIO


def _uint(stream: BytesIO) -> int:
    value = 0
    for shift in range(0, 32, 7):
        byte = stream.read(1)
        if not byte:
            break
        value |= (byte[0] & 127) << shift
        if byte[0] < 128 and value < 2**32:
            return value
    raise ValueError("Invalid Wasm section length or index")


def contract_code(code: bytes) -> bytes:
    """Keep only deploy and call exports. Preserve the original compiled instructions."""
    stream = BytesIO(code)
    if stream.read(8) != b"\0asm\x01\0\0\0":
        raise ValueError("Expected a Wasm 1.0 contract")
    while section := stream.read(1):
        start = stream.tell()
        size = _uint(stream)
        end = stream.tell() + size
        if section != b"\x07":
            stream.seek(end)
            continue
        functions: dict[bytes, bytes] = {}
        for _ in range(_uint(stream)):
            entry = stream.tell()
            name = stream.read(_uint(stream))
            kind = stream.read(1)
            _uint(stream)
            if kind == b"\0" and name in (b"deploy", b"call"):
                functions[name] = code[entry : stream.tell()]
        if stream.tell() != end or len(functions) != 2:
            raise ValueError("Expected deploy and call in the Wasm export table")
        # Two short names and two u32 function indices always fit one length byte.
        exports = b"\x02" + b"".join(functions.values())
        return code[:start] + bytes([len(exports)]) + exports + code[end:]
    raise ValueError("Missing Wasm export table")
