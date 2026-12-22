import argparse
import sys
from dataclasses import replace

from src.config import WHISPER_MODELS, Settings
from src.models import Clip
from src.pipeline import read_manifest, run_pipeline


def main() -> int:
    parser = argparse.ArgumentParser(description="Auto Shorts Pipeline — cortes verticais com IA")
    parser.add_argument("url", help="Link HTTPS de YouTube, Twitch, Kick ou Vimeo")
    parser.add_argument("--clips", type=int, default=3, choices=range(1, 11))
    parser.add_argument("--model", choices=WHISPER_MODELS)
    parser.add_argument("--upload", action="store_true", help="Enviar cortes ao YouTube")
    args = parser.parse_args()
    try:
        settings = Settings.load()
        if args.model:
            settings = replace(settings, whisper_model=args.model)
        folder = run_pipeline(
            args.url,
            args.clips,
            settings,
            lambda message, percent: print(f"[{percent:4.0%}] {message}", flush=True),
        )
        manifest = read_manifest(folder)
        for warning in manifest["warnings"]:
            print(f"Aviso: {warning}")
        print(f"Arquivos: {folder}")
        if args.upload:
            from src.publishers.youtube import upload_video

            for item in manifest["clips"]:
                receipt = upload_video(folder / item["video"], Clip.model_validate(item), settings)
                print(f"YouTube ({receipt['privacy']}): {receipt['url']}")
        return 0
    except KeyboardInterrupt:
        print("Execução interrompida. Arquivos já gerados foram preservados.", file=sys.stderr)
        return 130
    except Exception as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
