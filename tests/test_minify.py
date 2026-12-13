"""Unit tests for Prompt Token Minifier."""

from typer.testing import CliRunner
from token_atlas.cli import app
from token_atlas.minify import (
    compact_json_blocks,
    minify_prompt,
    MinificationResult,
)

runner = CliRunner()


def test_compact_json_blocks():
    pretty_json = """{
      "model": "gpt-4o",
      "temperature": 0.7,
      "messages": [
        {
          "role": "user",
          "content": "Hello"
        }
      ]
    }"""
    compacted = compact_json_blocks(pretty_json)
    assert "\n" not in compacted
    assert "  " not in compacted
    assert '"model":"gpt-4o"' in compacted


def test_minify_prompt():
    raw_prompt = """
    System Prompt: You are an expert AI assistant.   
    
    
    Here is the schema:
    {
      "key": "value",
      "count": 42
    }
    
    
    Please process the request.    
    """
    res = minify_prompt(raw_prompt, tokenizer_id="mock")
    assert isinstance(res, MinificationResult)
    assert res.bytes_saved > 0
    assert res.minified_char_count < res.original_char_count
    assert "\n\n\n" not in res.minified_text


def test_cli_minify_command(tmp_path):
    sample = tmp_path / "prompt.txt"
    sample.write_text("Hello world!   \n\n\n\nSecond line.   ", encoding="utf-8")

    out_file = tmp_path / "minified.txt"
    result = runner.invoke(app, [
        "minify",
        "--file", str(sample),
        "--out", str(out_file),
        "--tokenizer", "mock",
    ])
    assert result.exit_code == 0
    assert "Prompt Token Minification Summary" in result.output
    assert out_file.exists()
    assert "\n\n\n" not in out_file.read_text(encoding="utf-8")


def test_compact_embedded_json_and_ignore_non_json():
    prompt = (
        "Schema:\n"
        "{\n"
        '  "key": "value",\n'
        '  "nested": {\n'
        '    "items": [1, 2, 3]\n'
        "  }\n"
        "}\n"
        "Keep placeholders like {user_id} and [optional] intact."
    )
    compacted = compact_json_blocks(prompt)
    assert '{"key":"value","nested":{"items":[1,2,3]}}' in compacted
    assert "{user_id}" in compacted
    assert "[optional]" in compacted


def test_minify_preserves_fenced_code_blocks_while_compressing_prose():
    prompt = (
        "Intro   \n\n\n\n"
        "```python\n"
        "def foo():   \n"
        "\n\n\n"
        "    return 1\n"
        "```\n\n\n\n"
        "Outro   "
    )
    res = minify_prompt(prompt, tokenizer_id="mock")
    assert "```python\ndef foo():   \n\n\n\n    return 1\n```" in res.minified_text
    assert "Intro\n\n```python" in res.minified_text
    assert "```\n\nOutro" == res.minified_text[-len("```\n\nOutro"):]


