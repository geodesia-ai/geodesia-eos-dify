from typing import Any

from dify_plugin import ToolProvider
from dify_plugin.errors.tool import ToolProviderCredentialValidationError

from eos_core import configura


class GeodesiaEosProvider(ToolProvider):
    def _validate_credentials(self, credentials: dict[str, Any]) -> None:
        P = configura.prova(credentials)
        if P: raise ToolProviderCredentialValidationError(P[0])
