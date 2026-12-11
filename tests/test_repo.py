"""Kiểm tra cú pháp Python (file .py + ô code trong notebook) và vệ sinh repo (không bí mật, không video/ảnh, không file nặng)."""
import json
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TRACKED = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines()

MEDIA_EXT = {".flv", ".mp4", ".ts", ".mkv", ".zip", ".jpg", ".jpeg", ".png", ".webp", ".gif"}
MAX_BYTES = 1_000_000
# Dấu hiệu cookie / token bị dán nhầm vào code (ghép chuỗi để file này không tự khớp chính nó)
SECRET_PATTERNS = [
    re.compile(p) for p in (
        r"i18n" + r"_redirected",
        r"Cookie" + r"Consent",
        r"\.bigo\.tv\t(TRUE|FALSE)\t",
        r"gh[pousr]" + r"_[A-Za-z0-9]{30,}",
        r"github" + r"_pat_[A-Za-z0-9_]{30,}",
        r"COOKIES" + r"_TXT\s*=",
    )
]


def notebook_cells(path):
    nb = json.loads((ROOT / path).read_text(encoding="utf-8"))
    return [(i, "".join(c["source"])) for i, c in enumerate(nb["cells"]) if c["cell_type"] == "code"]


@pytest.mark.parametrize("path", [p for p in TRACKED if p.endswith(".py")])
def test_python_syntax(path):
    compile((ROOT / path).read_text(encoding="utf-8"), path, "exec")


@pytest.mark.parametrize("path", [p for p in TRACKED if p.endswith(".ipynb")])
def test_notebook_syntax(path):
    for i, src in notebook_cells(path):
        compile(src, f"{path} [ô {i}]", "exec")


def test_no_media_or_large_files():
    bad = [p for p in TRACKED if Path(p).suffix.lower() in MEDIA_EXT]
    big = [p for p in TRACKED if (ROOT / p).exists() and (ROOT / p).stat().st_size > MAX_BYTES]
    assert not bad, f"Video/ảnh không được đưa lên repo: {bad}"
    assert not big, f"File lớn hơn {MAX_BYTES // 1000} KB: {big}"


def test_no_secrets():
    hits = []
    for p in TRACKED:
        try:
            text = (ROOT / p).read_text(encoding="utf-8")
        except (UnicodeDecodeError, FileNotFoundError):
            continue
        hits += [f"{p}: {pat.pattern}" for pat in SECRET_PATTERNS if pat.search(text)]
    assert not hits, "Có vẻ có cookie/token trong repo:\n" + "\n".join(hits)
