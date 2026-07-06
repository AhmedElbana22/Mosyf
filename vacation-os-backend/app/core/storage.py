from abc import ABC, abstractmethod
from pathlib import Path

import aiofiles

from app.core.config import settings


class StorageBackend(ABC):
    """
    Anything that can persist a file and hand back a public URL.

    Swap LocalStorageBackend for an S3Backend or AzureBlobBackend later by
    implementing this same interface - UnitService and every route above it
    stays unchanged, since none of them know or care where bytes actually land.
    """

    @abstractmethod
    async def save(self, relative_path: str, content: bytes) -> str:
        """Persist content, return a URL the client can fetch it from."""

    @abstractmethod
    async def delete(self, url: str) -> None:
        """Remove a previously saved file, given the URL save() returned."""


class LocalStorageBackend(StorageBackend):
    """
    MVP backend: writes to local disk, served back out via FastAPI's
    StaticFiles mount (see app/main.py). Fine for a single-instance deploy;
    swap to real object storage once you're running more than one API
    process, since local disk isn't shared across instances.
    """

    def __init__(self, upload_dir: Path, public_base_url: str) -> None:
        self.upload_dir = upload_dir
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.public_base_url = public_base_url.rstrip("/")

    async def save(self, relative_path: str, content: bytes) -> str:
        dest = self.upload_dir / relative_path
        dest.parent.mkdir(parents=True, exist_ok=True)
        async with aiofiles.open(dest, "wb") as f:
            await f.write(content)
        return f"{self.public_base_url}/uploads/{relative_path}"

    async def delete(self, url: str) -> None:
        relative_path = url.split("/uploads/", 1)[-1]
        path = self.upload_dir / relative_path
        if path.exists():
            path.unlink()


storage_backend: StorageBackend = LocalStorageBackend(
    upload_dir=Path(settings.UPLOAD_DIR), public_base_url=settings.PUBLIC_BASE_URL
)
