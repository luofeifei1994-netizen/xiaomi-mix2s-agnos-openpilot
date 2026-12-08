#!/usr/bin/env python3
"""Minimal pure-Python Android sparse image <-> raw ext4 image converter."""
import os
import struct
import sys

SPARSE_MAGIC = 0xED26FF3A
CHUNK_RAW = 0xCAC1
CHUNK_FILL = 0xCAC2
CHUNK_DONT_CARE = 0xCAC3
CHUNK_CRC32 = 0xCAC4


def simg2img(src_path: str, dst_path: str) -> None:
    with open(src_path, "rb") as src, open(dst_path, "wb") as dst:
        hdr = src.read(28)
        magic, major, minor, file_hdr_sz, chunk_hdr_sz, blk_sz, total_blks, total_chunks, _ = struct.unpack(
            "<IHHHHIIII", hdr
        )
        assert magic == SPARSE_MAGIC, f"Bad sparse magic: {hex(magic)}"
        if file_hdr_sz > 28:
            src.seek(file_hdr_sz - 28, os.SEEK_CUR)

        out_blocks = 0
        for _ in range(total_chunks):
            ch = src.read(12)
            ctype, _, chunk_sz, total_sz = struct.unpack("<HHII", ch)
            if chunk_hdr_sz > 12:
                src.seek(chunk_hdr_sz - 12, os.SEEK_CUR)
            data_sz = total_sz - chunk_hdr_sz

            if ctype == CHUNK_RAW:
                remaining = chunk_sz * blk_sz
                assert data_sz == remaining
                while remaining > 0:
                    buf = src.read(min(remaining, 4 * 1024 * 1024))
                    dst.write(buf)
                    remaining -= len(buf)
                out_blocks += chunk_sz
            elif ctype == CHUNK_FILL:
                assert data_sz == 4
                fill_val = src.read(4)
                block = fill_val * (blk_sz // 4)
                for _ in range(chunk_sz):
                    dst.write(block)
                out_blocks += chunk_sz
            elif ctype == CHUNK_DONT_CARE:
                assert data_sz == 0
                dst.seek(chunk_sz * blk_sz, os.SEEK_CUR)
                out_blocks += chunk_sz
            elif ctype == CHUNK_CRC32:
                src.seek(data_sz, os.SEEK_CUR)
            else:
                raise ValueError(f"Unknown chunk type {hex(ctype)}")

        dst.truncate(total_blks * blk_sz)
        assert out_blocks == total_blks, f"Block mismatch: {out_blocks} != {total_blks}"
        print(f"Converted {src_path} -> {dst_path} ({total_blks * blk_sz} bytes)")


def img2simg(src_path: str, dst_path: str, blk_sz: int = 4096) -> None:
    file_sz = os.path.getsize(src_path)
    assert file_sz % blk_sz == 0, f"Size {file_sz} not aligned to {blk_sz}"
    total_blks = file_sz // blk_sz
    zero_blk = b"\x00" * blk_sz

    # Build chunks list: (ctype, block_count, start_block)
    chunks = []
    max_raw_blks = 16384  # 64 MiB per raw chunk for fastboot compatibility
    with open(src_path, "rb") as src:
        blk_idx = 0
        while blk_idx < total_blks:
            data = src.read(blk_sz)
            if data == zero_blk:
                if chunks and chunks[-1][0] == CHUNK_DONT_CARE:
                    chunks[-1][1] += 1
                else:
                    chunks.append([CHUNK_DONT_CARE, 1, blk_idx])
            else:
                if chunks and chunks[-1][0] == CHUNK_RAW and chunks[-1][1] < max_raw_blks:
                    chunks[-1][1] += 1
                else:
                    chunks.append([CHUNK_RAW, 1, blk_idx])
            blk_idx += 1

    with open(src_path, "rb") as src, open(dst_path, "wb") as dst:
        dst.write(struct.pack("<IHHHHIIII", SPARSE_MAGIC, 1, 0, 28, 12, blk_sz, total_blks, len(chunks), 0))
        for ctype, count, start_blk in chunks:
            if ctype == CHUNK_DONT_CARE:
                dst.write(struct.pack("<HHII", CHUNK_DONT_CARE, 0, count, 12))
            elif ctype == CHUNK_RAW:
                byte_len = count * blk_sz
                dst.write(struct.pack("<HHII", CHUNK_RAW, 0, count, 12 + byte_len))
                src.seek(start_blk * blk_sz)
                rem = byte_len
                while rem > 0:
                    buf = src.read(min(rem, 4 * 1024 * 1024))
                    dst.write(buf)
                    rem -= len(buf)
    print(f"Converted {src_path} -> {dst_path} ({len(chunks)} chunks, {os.path.getsize(dst_path)} bytes)")


if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[1] not in ("simg2img", "img2simg"):
        print("Usage: sparse_img.py <simg2img|img2simg> <src> <dst>")
        sys.exit(1)
    if sys.argv[1] == "simg2img":
        simg2img(sys.argv[2], sys.argv[3])
    else:
        img2simg(sys.argv[2], sys.argv[3])
