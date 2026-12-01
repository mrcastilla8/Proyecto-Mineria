from typing import Any, Protocol

from .contracts import Metadata, ModuleStatus


class Provider(Protocol):
    """Cada autor implementa este puerto en su módulo, sin editar el núcleo."""

    def status(self) -> ModuleStatus: ...

    def artifacts(self) -> list[Metadata]: ...

    async def invoke(self, operation: str, arguments: dict[str, Any]) -> Any: ...
