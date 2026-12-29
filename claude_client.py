"""Bedrock Converse access and saved-reply helpers. Only used when Claude is re-run; replay needs none of the AWS parts."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Callable

Log = Callable[[str], None]


def quiet(_: str) -> None:
    return None


class ClaudeUnavailable(RuntimeError):
    """Claude cannot be called: no credentials or no model configured."""


class ClaudeCallError(RuntimeError):
    """Bedrock refused or failed a call. Replies saved before the failure are kept, so the run can be resumed."""


def settings(env_file: Path | None = None) -> tuple[str, str]:
    """(model_id, region) from the environment, loading `env_file` first if it exists."""
    from dotenv import load_dotenv

    if env_file is not None and Path(env_file).exists():
        load_dotenv(env_file)
    model_id = os.environ.get('MODEL_ID')
    if not model_id:
        raise ClaudeUnavailable('MODEL_ID is not set: copy .env.example to .env and set MODEL_ID to a model or inference profile ID')
    return model_id, os.environ.get('AWS_DEFAULT_REGION', 'us-east-1')


def credentials_available() -> bool:
    import boto3

    return boto3.Session().get_credentials() is not None


def make_client(region: str) -> Any:
    import boto3
    from botocore.config import Config

    if not credentials_available():
        raise ClaudeUnavailable('no AWS credentials found: set them up (for example `aws login`) or run without --run-claude to replay the reference replies')
    return boto3.client('bedrock-runtime', region_name=region, config=Config(retries={'max_attempts': 5, 'mode': 'adaptive'}))


def call(client: Any, request: dict) -> dict:
    from botocore.exceptions import ClientError

    try:
        return client.converse(**request)
    except ClientError as e:
        error = e.response['Error']
        raise ClaudeCallError(f"{error['Code']}: {error['Message']}") from e


def save_reply(path: Path, response: dict) -> None:
    """Save a reply without boto3's ResponseMetadata (request ID and headers)."""
    kept = {k: v for k, v in response.items() if k != 'ResponseMetadata'}
    Path(path).write_text(json.dumps(kept, default=str), encoding='utf-8')


def read_reply(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding='utf-8'))


def model_folder(model_id: str) -> str:
    return re.sub(r'[^A-Za-z0-9._-]', '_', model_id)


def raw_dir_for(base: Path, model_id: str) -> Path:
    return Path(base) / model_folder(model_id) / 'raw'


def find_raw_dir(base: Path) -> Path:
    """The single `<model>/raw` folder under `base`, for replaying saved replies without knowing the model."""
    folders = sorted(p for p in Path(base).glob('*/raw') if p.is_dir())
    if len(folders) != 1:
        raise FileNotFoundError(f'expected exactly one <model>/raw folder under {base}, found {len(folders)}')
    return folders[0]
