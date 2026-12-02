"""v0.3: every `abt ...` command in the README's shell blocks parses with the real CLI
parser, so the "내 데이터로 5분 안에 써 보기" section cannot drift from the flags."""

import re
import shlex

import pytest

from abt.cli import build_parser
from abt.paths import ROOT


def _readme_commands() -> list[str]:
    text = (ROOT / "README.md").read_text()
    blocks = re.findall(r"```(?:sh|yaml)\n(.*?)```", text, re.S)
    cmds = []
    for block in blocks:
        for line in block.splitlines():
            line = line.strip().lstrip("- ").removeprefix("run: |").strip()
            line = re.sub(r"^uv run ", "", line)
            if line.startswith("abt "):
                cmds.append(line.split("#")[0].split("||")[0].split(">")[0].strip())
    return cmds


def test_readme_has_the_quickstart_commands():
    cmds = _readme_commands()
    assert any(c.startswith("abt scan iac") for c in cmds)
    assert any(c.startswith("abt scan account") for c in cmds)
    assert any(c.startswith("abt tools fetch") for c in cmds)


@pytest.mark.parametrize("cmd", _readme_commands())
def test_readme_command_parses(cmd):
    argv = shlex.split(cmd)[1:]
    build_parser().parse_args(argv)
