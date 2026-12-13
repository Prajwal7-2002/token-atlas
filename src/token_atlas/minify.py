"""Prompt Minifier & Whitespace Compactor.

Losslessly reduces token count by:
1. Compacting embedded JSON blocks and schemas (removing spacing without altering structure).
2. Collapsing redundant newlines (3+ newlines -> 2).
3. Stripping trailing whitespace per line.
4. Preserving code blocks (triple backticks) while compressing surrounding prose.
"""

import json
import re
from typing import Optional
from pydantic import BaseModel, Field

from token_atlas.registry import TokenizerRegistry


class MinificationResult(BaseModel):
    """Result of lossless prompt token minification."""
    original_text: str
    minified_text: str
    original_char_count: int
    minified_char_count: int
    original_byte_count: int
    minified_byte_count: int
    bytes_saved: int
    char_reduction_pct: float
    original_tokens: Optional[int] = None
    minified_tokens: Optional[int] = None
    tokens_saved: Optional[int] = None
    token_reduction_pct: Optional[float] = None


def compact_json_blocks(text: str) -> str:
    """Compact embedded JSON objects and arrays within text without altering structure."""
    decoder = json.JSONDecoder()
    out: list[str] = []
    pos = 0
    n = len(text)

    while pos < n:
        match = re.search(r"[\{\[]", text[pos:])
        if not match:
            out.append(text[pos:])
            break
        start = pos + match.start()
        out.append(text[pos:start])
        try:
            parsed, end = decoder.raw_decode(text, start)
        except json.JSONDecodeError:
            out.append(text[start])
            pos = start + 1
            continue
        if isinstance(parsed, (dict, list)):
            out.append(json.dumps(parsed, separators=(",", ":"), ensure_ascii=False))
            pos = end
        else:
            out.append(text[start])
            pos = start + 1

    return "".join(out)


def _minify_prose(segment: str, *, compact_json: bool, normalize_newlines: bool) -> str:
    """Compress a non-fenced prose segment."""
    if compact_json:
        segment = compact_json_blocks(segment)
    segment = "\n".join(line.rstrip() for line in segment.split("\n"))
    if normalize_newlines:
        segment = re.sub(r"\n{3,}", "\n\n", segment)
    return segment


def minify_prompt(
    text: str,
    compact_json: bool = True,
    normalize_newlines: bool = True,
    tokenizer_id: Optional[str] = "gpt-4o",
    registry: Optional[TokenizerRegistry] = None,
) -> MinificationResult:
    """Losslessly compact text to minimize token consumption before model dispatch."""
    orig_chars = len(text)
    orig_bytes = len(text.encode("utf-8"))

    # Preserve fenced triple-backtick code blocks while compressing surrounding prose
    parts = re.split(r"(```[\s\S]*?```)", text)
    processed_parts = [
        part if i % 2 == 1 else _minify_prose(
            part, compact_json=compact_json, normalize_newlines=normalize_newlines
        )
        for i, part in enumerate(parts)
    ]
    processed = "".join(processed_parts).strip()

    min_chars = len(processed)
    min_bytes = len(processed.encode("utf-8"))
    bytes_saved = max(0, orig_bytes - min_bytes)
    char_reduction = round((orig_chars - min_chars) / max(1, orig_chars) * 100, 2)

    # Calculate token delta if a tokenizer is requested
    orig_toks = None
    min_toks = None
    toks_saved = None
    tok_reduction = None

    if tokenizer_id:
        reg = registry or TokenizerRegistry()
        try:
            res_orig = reg.tokenize(tokenizer_id, text)
            res_min = reg.tokenize(tokenizer_id, processed)
            orig_toks = res_orig.token_count
            min_toks = res_min.token_count
            toks_saved = max(0, orig_toks - min_toks)
            tok_reduction = round(toks_saved / max(1, orig_toks) * 100, 2)
        except Exception:
            pass

    return MinificationResult(
        original_text=text,
        minified_text=processed,
        original_char_count=orig_chars,
        minified_char_count=min_chars,
        original_byte_count=orig_bytes,
        minified_byte_count=min_bytes,
        bytes_saved=bytes_saved,
        char_reduction_pct=char_reduction,
        original_tokens=orig_toks,
        minified_tokens=min_toks,
        tokens_saved=toks_saved,
        token_reduction_pct=tok_reduction,
    )

