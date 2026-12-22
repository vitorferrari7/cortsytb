import argparse

from filelock import FileLock
from google_auth_oauthlib.flow import InstalledAppFlow

from src.config import Settings
from src.publishers.youtube import SCOPES, save_token


def main():
    parser = argparse.ArgumentParser(description="Conectar um canal do YouTube por OAuth2.")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--bind-address", default="127.0.0.1")
    args = parser.parse_args()
    settings = Settings.load()
    if not settings.client_secrets.is_file():
        parser.error(f"Salve seu cliente OAuth Desktop em {settings.client_secrets}")
    settings.token_file.parent.mkdir(parents=True, exist_ok=True)
    flow = InstalledAppFlow.from_client_secrets_file(str(settings.client_secrets), SCOPES)
    with FileLock(str(settings.token_file) + ".lock", timeout=1):
        credentials = flow.run_local_server(
            host="localhost",
            bind_addr=args.bind_address,
            port=args.port,
            open_browser=not args.no_browser,
            access_type="offline",
            prompt="consent",
            authorization_prompt_message="Abra este link no navegador:\n{url}",
            success_message="Canal conectado. Pode fechar esta janela.",
            timeout_seconds=300,
        )
        save_token(credentials, settings.token_file)
    print("Canal conectado. Token salvo na pasta credentials.")


if __name__ == "__main__":
    main()
