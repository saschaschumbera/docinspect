"""Aufruf der Codex CLI (ChatGPT-Abo) mit erzwungenem JSON-Schema."""

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path


class CodexError(RuntimeError):
    pass


def run_codex(prompt: str, schema: dict, stdin: str = "", search: bool = False, timeout: int = 240) -> dict:
    exe = shutil.which("codex")
    if exe is None:
        raise CodexError("Codex CLI nicht gefunden")
    with tempfile.TemporaryDirectory() as tmp:
        schema_path, out = Path(tmp) / "schema.json", Path(tmp) / "out.json"
        schema_path.write_text(json.dumps(schema), encoding="utf-8")
        cmd = [exe] + (["--search"] if search else []) + [
            "exec", "--ephemeral", "--skip-git-repo-check", "-s", "read-only",
            "-C", tmp, "--output-schema", str(schema_path), "-o", str(out)]
        if model := os.environ.get("DOCINSPECT_CODEX_MODEL"):
            cmd += ["-m", model]
        # stdin immer explizit übergeben: ohne Eingabe wartet Codex sonst unbegrenzt darauf.
        try:
            proc = subprocess.run(cmd + [prompt], input=stdin, capture_output=True, text=True,
                                  encoding="utf-8", timeout=timeout)
        except subprocess.TimeoutExpired as e:
            raise CodexError(f"Codex-Timeout nach {timeout} s") from e
        if proc.returncode != 0 or not out.exists():
            raise CodexError(f"Codex fehlgeschlagen ({proc.returncode}): {proc.stderr[-500:]}")
        return json.loads(out.read_text(encoding="utf-8"))
