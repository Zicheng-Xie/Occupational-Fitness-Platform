"""Platform-specific locations for independently installed Python environments."""

import json
import os
import subprocess
from pathlib import Path


def environment_python(directory: str | Path) -> Path:
    """Return the native interpreter path without invoking a shell or changing PATH."""
    directory = Path(directory)
    return directory / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def local_reranker_settings(root: Path) -> dict:
    """Probe the isolated native environment and record the actual scoring device."""
    script = (
        "import json,torch,importlib.metadata as m; "
        "print(json.dumps({'expected_versions': {'FlagEmbedding': m.version('FlagEmbedding'), "
        "'torch': m.version('torch')}, 'device': "
        "'cuda:0' if torch.cuda.is_available() else "
        "'mps' if torch.backends.mps.is_available() else 'cpu', 'use_fp16': False}))"
    )
    interpreter = environment_python(root / ".runtime/flag_gpu")
    return json.loads(subprocess.check_output([str(interpreter), "-c", script], text=True))
