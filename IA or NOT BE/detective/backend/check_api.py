"""Un appel minuscule par fournisseur configuré. N'affiche jamais de clé."""

import argparse
import sys
import time

from openai import APIStatusError, OpenAIError

from backend.brain.openai_compat import (
    _read_fallback_models,
    create_client,
    request_options,
)
from backend.config import MissingAPIKeyError, Provider, Settings, load_settings


def _providers(settings: Settings) -> tuple[Provider, ...]:
    if settings.providers:
        return settings.providers
    return tuple(
        Provider(
            settings.base_url,
            model,
            "LLM_API_KEY",
            settings.api_key,
            settings.api_key_source,
        )
        for model in dict.fromkeys((settings.model, *_read_fallback_models()))
    )


def check(provider: Provider) -> tuple[bool, str]:
    started = time.monotonic()
    code = ""
    try:
        client = create_client(provider.base_url, provider.api_key or "")
        response = client.chat.completions.create(
            model=provider.model,
            messages=[{"role": "user", "content": "Réponds uniquement : OK"}],
            **request_options(provider.model),
        )
        choices = response.choices
        if not (choices and (choices[0].message.content or "").strip()):
            code = "réponse vide"
    except APIStatusError as error:
        code = f"HTTP {error.status_code}"
    except OpenAIError as error:
        code = type(error).__name__
    result = "ÉCHEC" if code else "OK"
    return not code, f"{result:5}  {time.monotonic() - started:5.1f} s  {code}".rstrip()


def _print_key_sources(providers: tuple[Provider, ...]) -> None:
    for name, source in dict((p.key_name, p.key_source) for p in providers).items():
        print(f"Clé {name} : {source}")
    print()


def list_models(providers: tuple[Provider, ...]) -> int:
    succeeded = False
    seen: set[tuple[str, str]] = set()
    for provider in providers:
        if (provider.base_url, provider.key_name) in seen:
            continue
        seen.add((provider.base_url, provider.key_name))
        if not provider.api_key:
            print(f"{provider.base_url}  IGNORÉ ({provider.key_name} absente)")
            continue
        try:
            client = create_client(provider.base_url, provider.api_key)
            names = sorted(m.id.removeprefix("models/") for m in client.models.list())
        except APIStatusError as error:
            print(f"{provider.base_url}  ÉCHEC  HTTP {error.status_code}", flush=True)
        except OpenAIError as error:
            print(f"{provider.base_url}  ÉCHEC  {type(error).__name__}", flush=True)
        else:
            succeeded = True
            print(f"{provider.base_url}  {len(names)} modèles")
            for name in names:
                print(f"  {name}")
    return 0 if succeeded else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m backend.check_api")
    parser.add_argument(
        "--list", action="store_true", help="affiche les modèles de chaque fournisseur"
    )
    arguments = parser.parse_args(argv or [])
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    try:
        providers = _providers(load_settings())
    except MissingAPIKeyError as error:
        print(f"Configuration invalide : {error}", file=sys.stderr)
        return 1
    _print_key_sources(providers)
    if arguments.list:
        return list_models(providers)
    succeeded = False
    for provider in providers:
        label = f"{provider.base_url}  {provider.model}"
        if not provider.api_key:
            print(f"{label}  IGNORÉ ({provider.key_name} absente)", flush=True)
            continue
        ok, line = check(provider)
        succeeded = succeeded or ok
        print(f"{label}  {line}", flush=True)
    return 0 if succeeded else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
