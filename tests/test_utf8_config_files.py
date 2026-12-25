"""
Metadata and configuration files are UTF-8, so Datasette should read them
as UTF-8 whatever the platform's default encoding is. On Windows the default
is usually a legacy code page such as cp1252, which turns non-ASCII text in
these files into mojibake or raises UnicodeDecodeError.
"""

import builtins
import io
import json

import pytest
from click.testing import CliRunner

from datasette.app import Datasette
from datasette.cli import cli

TITLE = "Café ☃ 데이터"


@pytest.fixture
def legacy_default_encoding(monkeypatch):
    # Simulate a Windows machine whose default text encoding is cp1252:
    # text-mode opens that don't pass an explicit encoding get cp1252.
    real_open = io.open

    def open_with_cp1252_default(
        file, mode="r", buffering=-1, encoding=None, *args, **kwargs
    ):
        # pathlib passes encoding="locale" to mean the default encoding
        if "b" not in mode and encoding in (None, "locale"):
            encoding = "cp1252"
        return real_open(file, mode, buffering, encoding, *args, **kwargs)

    def text_encoding(encoding, stacklevel=2):
        # Ignore Python's UTF-8 mode, which would otherwise hide the default
        return "locale" if encoding is None else encoding

    monkeypatch.setattr(builtins, "open", open_with_cp1252_default)
    monkeypatch.setattr(io, "text_encoding", text_encoding)
    monkeypatch.setattr(io, "open", open_with_cp1252_default)


@pytest.mark.asyncio
async def test_config_dir_metadata_json_is_read_as_utf8(
    tmp_path, legacy_default_encoding
):
    (tmp_path / "metadata.json").write_text(
        json.dumps({"title": TITLE}, ensure_ascii=False), "utf-8"
    )
    ds = Datasette([], config_dir=tmp_path)
    await ds.invoke_startup()
    assert (await ds.get_instance_metadata())["title"] == TITLE


@pytest.mark.asyncio
async def test_config_dir_datasette_yaml_is_read_as_utf8(
    tmp_path, legacy_default_encoding
):
    (tmp_path / "datasette.yaml").write_text(
        f"plugins:\n  my-plugin:\n    greeting: {TITLE}\n", "utf-8"
    )
    ds = Datasette([], config_dir=tmp_path)
    await ds.invoke_startup()
    assert ds.plugin_config("my-plugin") == {"greeting": TITLE}


def test_serve_metadata_option_is_read_as_utf8(tmp_path, legacy_default_encoding):
    path = tmp_path / "metadata.json"
    path.write_text(json.dumps({"title": TITLE}, ensure_ascii=False), "utf-8")
    result = CliRunner().invoke(
        cli, ["serve", "--memory", "-m", str(path), "--get", "/"]
    )
    assert result.exit_code == 0, result.output
    assert f"<h1>{TITLE}</h1>" in result.output


def test_serve_config_option_is_read_as_utf8(tmp_path, legacy_default_encoding):
    path = tmp_path / "datasette.json"
    path.write_text(
        json.dumps(
            {
                "permissions": {"permissions-debug": {"id": "root"}},
                "plugins": {"my-plugin": {"greeting": TITLE}},
            },
            ensure_ascii=False,
        ),
        "utf-8",
    )
    result = CliRunner().invoke(
        cli,
        [
            "serve",
            "--memory",
            "-c",
            str(path),
            "--get",
            "/-/config.json",
            "--actor",
            '{"id": "root"}',
        ],
    )
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["plugins"]["my-plugin"]["greeting"] == TITLE
