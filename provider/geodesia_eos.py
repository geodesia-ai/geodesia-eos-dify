from typing import Any

from dify_plugin import ToolProvider
from dify_plugin.errors.tool import ToolProviderCredentialValidationError

from eos_core import configure


class GeodesiaEosProvider(ToolProvider):
    def _validate_credentials(self, credentials: dict[str, Any]) -> None:
        P = configure.try_it(credentials)
        if P: raise ToolProviderCredentialValidationError(P[0])
