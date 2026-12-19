import time
from typing import Optional, Type, Dict

from ..interface import KeyValueRepository

from .client import UnleashClient, UnleashFeatureFlag
from ..utils import EnvironmentRepository

__all__ = [
    'UnleashFeatureFlagRepository'
]


class UnleashFeatureFlagRepository(KeyValueRepository):
    def __init__(
            self,
            url_or_client: str | UnleashClient,
            instance_id: str,
            environment: str
    ):
        self._client = (
            UnleashClient(url_or_client)
            if isinstance(url_or_client, str)
            else url_or_client
        )
        self._instance_id = instance_id
        self._environment = environment
        self._ttl_seconds = 60
        self._flags: Dict[str, UnleashFeatureFlag] = {}
        self._fetched_at = 0.0
        self._refresh()

    def _refresh(self) -> None:
        feature_response = self._client.fetch_feature_flags(
            self._instance_id, self._environment
        )
        self._flags = {
            flag.name.lower(): flag
            for flag in feature_response.features
        }
        self._fetched_at = time.monotonic()

    def get_by_name(
            self, key_type: Type[KeyValueRepository.ValueType], key: str
    ) -> Optional[KeyValueRepository.ValueType]:
        if time.monotonic() - self._fetched_at >= self._ttl_seconds:
            self._refresh()
        flag = self._flags.get(key.lower())
        if flag is None or not flag.enabled:
            return None

        value_parser = EnvironmentRepository._VALUE_PARSERS.get(key_type, key_type)
        raw = flag.description
        if raw is None and key_type is bool:
            return True
        return value_parser(raw) if raw is not None else None

    def set_by_name(
            self, key: str, value: KeyValueRepository.ValueType
    ) -> Optional[KeyValueRepository.ValueType]:
        raise NotImplementedError("Unsupported operation")
