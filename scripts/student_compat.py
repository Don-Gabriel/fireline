"""Reindex the pinned Qwen3.5-2B GGUF for a llama.cpp reader before fused matrices.

No weight is recomputed. For this exact converter and quantisation each merged
matrix is a plain row concatenation with 1408 bytes per Q5_K row.
"""
from pathlib import Path
from shutil import copyfileobj
from struct import pack, unpack_from


def split(name, rows, offset, nbytes):
    layer, key, suffix = name.rsplit(".", 2)
    if key == "ssm_beta_alpha" and rows == 32:
        first, second, size = "ssm_beta", "ssm_alpha", 16
    elif key == "attn_qkv_gate" and rows == 8192:
        first, second, size = "attn_qkv", "attn_gate", 6144
    else:
        raise ValueError(f"Unexpected tensor shape for {name}")
    return [(f"{layer}.{first}.{suffix}", size, offset),
            (f"{layer}.{second}.{suffix}", rows - size, offset + size * nbytes // rows)]


def index(data):
    magic, version, count, kv = unpack_from("<4sIQQ", data)
    if (magic, version, count, kv) != (b"GGUF", 3, 299, 38):
        raise ValueError("Expected the pinned text-only Qwen3.5-2B GGUF")
    # Metadata includes an extensive multilingual vocabulary. Preserve it as-is.
    start = pos = data.index(pack("<Q", 18) + b"output_norm.weight")
    descriptors = []
    for _ in range(count):
        size, = unpack_from("<Q", data, pos)
        name = data[pos + 8:pos + 8 + size].decode("ascii")
        end = pos + 8 + size
        ndim, = unpack_from("<I", data, end)
        if not 1 <= ndim <= 4:
            raise ValueError(f"Unexpected dimensions for {name}")
        stop = end + 16 + ndim * 8
        if name.endswith((".attn_qkv_gate.weight", ".ssm_beta_alpha.weight")):
            width, rows, qtype, offset = unpack_from("<QQIQ", data, end + 4)
            if (ndim, width, qtype) != (2, 2048, 13):
                raise ValueError("Expected Q5_K with 2048 columns")
            for key, n, off in split(name, rows, offset, rows * 1408):
                descriptors.append(pack("<Q", len(key)) + key.encode("ascii")
                                   + pack("<IQQIQ", 2, width, n, qtype, off))
        else:
            descriptors.append(data[pos:stop])
        pos = stop
    if len(descriptors) != 335:
        raise ValueError("Expected two fused tensors per linear-attention layer")
    header = pack("<4sIQQ", magic, version, len(descriptors), kv)
    return header + data[24:start] + b"".join(descriptors), pos + (-pos % 32)


if __name__ == "__main__":
    folder = Path(__file__).resolve().parents[1] / "outputs"
    with (folder / "student-Q5_K_M.gguf").open("rb") as src:
        header, payload = index(src.read(16 * 1024 * 1024))
        src.seek(payload)
        with (folder / "student-compat.gguf").open("wb") as dst:
            dst.write(header + bytes(-len(header) % 32))
            copyfileobj(src, dst, 8 * 1024 * 1024)
