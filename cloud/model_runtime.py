"""Load a verified ONNX snapshot without retaining its serialized bytes in Python."""
import hashlib
from pathlib import Path
import tempfile
from threading import RLock

# lru_cache alone allows concurrent first loads during downloads of old media.
load_lock = RLock()


def load(path, size, digest):
    if not path.is_absolute() or not path.is_file() or path.stat().st_size != size:
        raise ValueError("Unexpected model size or path")
    with tempfile.TemporaryDirectory() as folder:
        snapshot = Path(folder) / "model.onnx"
        checksum = hashlib.sha256()
        remaining = size
        with path.open("rb") as source, snapshot.open("xb") as target:
            while remaining:
                block = source.read(min(remaining, 1024 * 1024))
                if not block:
                    raise ValueError("Truncated model")
                checksum.update(block)
                target.write(block)
                remaining -= len(block)
            if source.read(1) or checksum.hexdigest() != digest:
                raise ValueError("Unverified model")

        import onnxruntime as ort
        ort.disable_telemetry_events()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.enable_cpu_mem_arena = False
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        return ort.InferenceSession(str(snapshot), options, providers=["CPUExecutionProvider"])
