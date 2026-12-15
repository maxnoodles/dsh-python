from pathlib import Path


def workspace_path(root: Path, relative: str) -> Path:
    root = root.resolve(strict=True)
    requested = Path(relative)
    if requested.is_absolute():
        raise PermissionError("只接受相对于工作区的路径")
    target = (root / requested).resolve()
    if not target.is_relative_to(root):
        raise PermissionError("目标在工作区之外")
    return target
