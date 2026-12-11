"""Aufruf der Codex CLI (ChatGPT-Abo) mit erzwungenem JSON-Schema."""

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

# Codex ist ein Agent und verarbeitet hier fremde, nicht vertrauenswürdige Dokumente.
# Ohne Isolierung erbt jeder Aufruf die persönliche Codex-Konfiguration (MCP-Server,
# Hooks) und kann trotz "-s read-only" Dateien außerhalb seines Arbeitsordners lesen —
# per Prompt-Injection aus einer präparierten Abrechnung ausnutzbar. Nachgewiesen mit
# einer Kennwort-Datei: ohne diese Schalter gelesen, mit ihnen "kein Zugriff".
ISOLATION = [
    "--ignore-user-config",
    "--ignore-rules",
    *[
        arg
        for feature in (
            "shell_tool",
            "unified_exec",
            "browser_use",
            "browser_use_external",
            "computer_use",
            "in_app_browser",
            "apps",
            "skill_mcp_dependency_install",
            "tool_suggest",
        )
        for arg in ("--disable", feature)
    ],
]


DEFAULT_MODEL = "gpt-6-sol"


class CodexError(RuntimeError):
    pass


def run_codex(prompt: str, schema: dict, stdin: str = "", search: bool = False, timeout: int = 240) -> dict:
    exe = shutil.which("codex")
    if exe is None:
        raise CodexError("Codex CLI nicht gefunden")
    with tempfile.TemporaryDirectory() as tmp:
        schema_path, out = Path(tmp) / "schema.json", Path(tmp) / "out.json"
        schema_path.write_text(json.dumps(schema), encoding="utf-8")
        cmd = (
            [exe]
            + (["--search"] if search else [])
            + [
                "exec",
                "--ephemeral",
                "--skip-git-repo-check",
                "-s",
                "read-only",
                *ISOLATION,
                "-C",
                tmp,
                "--output-schema",
                str(schema_path),
                "-o",
                str(out),
            ]
        )
        # Modell fest vorgeben: Ohne Nutzerkonfiguration wählt Codex sein jeweiliges Standardmodell —
        # Eval-Ergebnisse wären dann nicht reproduzierbar (beobachtet: Wechsel auf ein neueres Modell,
        # das Beträge wieder umformatierte). Alle Eval-Zahlen stammen von DEFAULT_MODEL.
        cmd += [
            "-m",
            os.environ.get("DOCINSPECT_CODEX_MODEL") or DEFAULT_MODEL,
            "-c",
            'model_reasoning_effort="medium"',
        ]
        # stdin immer explizit übergeben: ohne Eingabe wartet Codex sonst unbegrenzt darauf.
        try:
            proc = subprocess.run(
                cmd + [prompt], input=stdin, capture_output=True, text=True, encoding="utf-8", timeout=timeout
            )
        except subprocess.TimeoutExpired as e:
            raise CodexError(f"Codex-Timeout nach {timeout} s") from e
        if proc.returncode != 0 or not out.exists():
            raise CodexError(f"Codex fehlgeschlagen ({proc.returncode}): {proc.stderr[-500:]}")
        return json.loads(out.read_text(encoding="utf-8"))
