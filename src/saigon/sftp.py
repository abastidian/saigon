import base64
import stat
import fnmatch
import tempfile
from pathlib import Path
from contextlib import contextmanager
from typing import Generator, Self, List, Optional

import paramiko

from .model import BaseModelNoExtra, TimeRange

__all__ = [
    'SftpCredentials',
    'SftpClient'
]


class SftpCredentials(BaseModelNoExtra):
    host: str
    port: int
    username: str
    password: str
    host_key: str


def _pkey_from_openssh(host_key: str) -> paramiko.PKey:
    parts = host_key.split()
    if len(parts) < 2:
        raise ValueError('host_key must be an OpenSSH public key (type + base64)')
    key_type, blob = parts[0], parts[1]
    key_cls = {
        'ssh-rsa': paramiko.RSAKey,
        'rsa-sha2-256': paramiko.RSAKey,
        'rsa-sha2-512': paramiko.RSAKey,
        'ssh-ed25519': paramiko.Ed25519Key,
        'ecdsa-sha2-nistp256': paramiko.ECDSAKey,
        'ecdsa-sha2-nistp384': paramiko.ECDSAKey,
        'ecdsa-sha2-nistp521': paramiko.ECDSAKey,
    }.get(key_type)
    if key_cls is None:
        raise ValueError(f'Unsupported SFTP host key type: {key_type}')
    return key_cls(data=base64.b64decode(blob))


class SftpClient:
    def __init__(self, credentials: SftpCredentials):
        self._transport = paramiko.Transport(
            (credentials.host, credentials.port)
        )
        self._transport.connect(
            hostkey=_pkey_from_openssh(credentials.host_key),
            username=credentials.username,
            password=credentials.password,
        )
        self._client = paramiko.SFTPClient.from_transport(self._transport)

    def list_files(
            self,
            remote_dir_path: Optional[str] = ".",
            date_range: Optional[TimeRange] = None,
            pattern: Optional[str | None] = None
    ) -> List:
        filtered = []

        for attr in self._client.listdir_attr(remote_dir_path):
            if attr.st_mode is not None and stat.S_ISDIR(attr.st_mode):
                continue
            if pattern and not fnmatch.fnmatch(attr.filename, pattern):
                continue

            if date_range:
                if attr.st_mtime is None:
                    continue
                if not (
                    date_range.start.timestamp()
                    <= attr.st_mtime
                    <= date_range.end.timestamp()
                ):
                    continue

            filtered.append(attr.filename)

        return filtered

    @contextmanager
    def download(self, remote_path: str):
        with tempfile.NamedTemporaryFile(
                prefix=Path(remote_path).stem
        ) as temp_file:
            self._client.get(remote_path, temp_file.name)
            yield temp_file

    def close(self):
        if self._client:
            self._client.close()
        if self._transport:
            self._transport.close()

    @classmethod
    @contextmanager
    def client(cls, credentials: SftpCredentials) -> Generator[Self]:
        sftp_client = None
        try:
            sftp_client = SftpClient(credentials)
            yield sftp_client
        finally:
            if sftp_client:
                sftp_client.close()
