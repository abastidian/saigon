import uuid
import json
from datetime import datetime, timezone, timedelta
from typing import Dict, Optional, Tuple, override

from requests import Request
import jwt
from jwt import PyJWKClient

from botocore.awsrequest import AWSRequest
from botocore.auth import SigV4Auth
from botocore.credentials import Credentials

from pydantic import Field, BaseModel

from ..interface import RequestAuthorizer
from ..rest import RestClient
from .cognito import (
    CognitoClientConfig, CognitoClient
)

__all__ = [
    'SIGv4RequestAuthorizer',
    'AwsSIGv4RestClient'
]


class SigV4Credentials(BaseModel):
    access_key: str = Field(validation_alias='AccessKeyId')
    secret_key: str = Field(validation_alias='SecretKey')
    token: str = Field(validation_alias='SessionToken')
    user_id: uuid.UUID
    expiration: Optional[datetime] = Field(
        default=None, validation_alias='Expiration'
    )


class SIGv4RequestAuthorizer(RequestAuthorizer):
    _CREDENTIAL_SKEW = timedelta(minutes=1)

    def __init__(self, cognito_client: CognitoClient):
        self._client = cognito_client
        self._current_user: Optional[str] = None
        self._logins: Dict[str, SigV4Credentials] = {}
        self._id_tokens: Dict[str, str] = {}
        self._jwks_client: Optional[PyJWKClient] = None

    @property
    def current_user(self) -> Optional[Tuple[str, uuid.UUID]]:
        """Returns the currently logged-in username and their UUID identity.

        Returns:
            Optional[Tuple[str, uuid.UUID]]: A tuple containing the username and
                their UUID if a user is logged in, otherwise None.
        """
        if not self._current_user:
            return None
        return self._current_user, self._logins[self._current_user].user_id

    def login(
            self, username: str, password: str
    ) -> SigV4Credentials:
        """Logs in a user via Cognito and retrieves IAM credentials.

        This method performs the user authentication against Cognito, extracts
        the user's UUID from the ID token, obtains temporary AWS IAM credentials,
        and stores them internally for subsequent authenticated requests.

        Args:
            username (str): The username for login.
            password (str): The password for login.

        Returns:
            SigV4Credentials: The AWS IAM credentials obtained from Cognito.
        """
        login_result = self._client.login_user(
            username, password
        )
        id_token = login_result['IdToken']
        user_id = uuid.UUID(self._decode_id_token(id_token).get('sub'))
        login_credentials = self._client.get_iam_credentials(id_token)
        self._current_user = username
        self._id_tokens[username] = id_token
        self._logins[username] = SigV4Credentials(
            **login_credentials, user_id=user_id
        )
        return self._logins[username]

    def switch_user(self, username: str) -> uuid.UUID:
        """Switches the active user for subsequent requests.

        The user must have previously logged in using the `login` method.
        This updates the internal state to use the credentials of the specified user.

        Args:
            username (str): The username to switch to.

        Returns:
            uuid.UUID: The UUID of the newly active user.

        Raises:
            KeyError: If the provided `username` has not logged in previously.
        """
        if (credentials := self._logins.get(username, None)) is None:
            raise KeyError(f"Invalid username={username}")

        self._current_user = username
        return credentials.user_id

    def _decode_id_token(self, id_token: str) -> dict:
        config = getattr(self._client, '_config', None)
        region = getattr(self._client, 'aws_region', None)
        user_pool_id = getattr(config, 'user_pool_id', None)
        client_id = getattr(config, 'client_id', None)
        if not (region and user_pool_id):
            raise ValueError(
                'Cognito user pool id and region are required to verify IdToken'
            )
        jwks_url = (
            f"https://cognito-idp.{region}.amazonaws.com/"
            f"{user_pool_id}/.well-known/jwks.json"
        )
        if self._jwks_client is None:
            self._jwks_client = PyJWKClient(jwks_url)
        signing_key = self._jwks_client.get_signing_key_from_jwt(id_token)
        return jwt.decode(
            id_token,
            signing_key.key,
            algorithms=["RS256"],
            audience=client_id,
        )

    def _ensure_fresh_credentials(self) -> SigV4Credentials:
        credentials = self._logins[self._current_user]
        expiration = credentials.expiration
        if expiration is not None and expiration.tzinfo is None:
            expiration = expiration.replace(tzinfo=timezone.utc)
        if (
            expiration is not None
            and expiration <= datetime.now(timezone.utc) + self._CREDENTIAL_SKEW
        ):
            id_token = self._id_tokens[self._current_user]
            refreshed = self._client.get_iam_credentials(id_token)
            credentials = SigV4Credentials(
                **refreshed, user_id=credentials.user_id
            )
            self._logins[self._current_user] = credentials
        return credentials

    @staticmethod
    def _signing_body(data) -> str | bytes:
        if data in (None, ''):
            return ''
        if isinstance(data, (str, bytes)):
            return data
        return json.dumps(data, separators=(',', ':'), ensure_ascii=False)

    @override
    def authorize(self, request: Request) -> Request:
        """Implementation that signs an AWSRequest using SigV4 authentication with
        the current user's credentials, which must be present or else this operation
        will fail.

        Args:
            request (Request): The Request object to be signed.

        Returns:
            Request: The signed Request object.

        Raises:
            ValueError: If no user is currently logged in.
                """
        if not self._current_user:
            raise ValueError('User is not logged in')

        credentials = self._ensure_fresh_credentials()
        body = self._signing_body(request.data)
        aws_signed_request = AWSRequest(
            method=request.method,
            url=request.url,
            headers=request.headers,
            data=body,
            params=request.params
        )
        SigV4Auth(
            Credentials(
                credentials.access_key,
                credentials.secret_key,
                credentials.token,
            ),
            "execute-api",
            self._client.aws_region
        ).add_auth(aws_signed_request)

        return Request(
            method=aws_signed_request.method,
            url=aws_signed_request.url,
            headers=aws_signed_request.headers,
            data=body,
            params=aws_signed_request.params
        )


class AwsSIGv4RestClient(RestClient):
    """A REST client that integrates with AWS Cognito for authentication and SigV4 signing.

    This client extends `RestClientBase` to provide user login capabilities
    via Cognito and automatically sign all outgoing requests with AWS SigV4,
    using temporary IAM credentials obtained from Cognito.
    """

    def __init__(
            self,
            api_base_url: str,
            cognito_config: CognitoClientConfig
    ):
        """Initializes the AuthRestClient.

        Args:
            api_base_url (str): The base URL of the API service.
            cognito_config (CognitoClientConfig): Configuration for the Cognito client.
        """
        super().__init__(
            api_base_url,
            authorizer=SIGv4RequestAuthorizer(
                CognitoClient(cognito_config)
            )
        )

    @property
    def authorizer(self) -> SIGv4RequestAuthorizer:
        return self._authorizer
