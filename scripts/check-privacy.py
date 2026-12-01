"""Control de archivos versionados; no inspecciona recursos privados ajenos."""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DENIED = {".parquet", ".zip", ".pkl", ".pickle", ".joblib", ".npz", ".npy", ".pem", ".key", ".pt", ".pth", ".onnx"}
SECRETS = re.compile(r"(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{50,}|sk-[A-Za-z0-9]{32,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----)")


def inspect(path: str, content: bytes) -> list[str]:
    file = Path(path)
    failures = []
    if file.suffix.lower() in DENIED or (file.name.startswith(".env") and file.name != ".env.example"):
        failures.append("archivo restringido")
    if len(content) > 2_000_000:
        failures.append("archivo superior a 2 MB: requiere revisión de procedencia")
    if b"\0" in content:
        failures.append("binario inesperado")
    if SECRETS.search(content.decode("utf-8", errors="replace")):
        failures.append("posible secreto")
    return failures


def main():
    paths = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    failures = []
    for path in filter(None, paths):
        for failure in inspect(path, (ROOT / path).read_bytes()):
            failures.append(f"{path}: {failure}")
    if failures:
        raise SystemExit("\n".join(failures))
    print("Privacidad: archivos versionados sin extensiones restringidas, binarios o patrones de secreto detectados")


if __name__ == "__main__":
    main()
