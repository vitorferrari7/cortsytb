# Auto Shorts Pipeline

Transforme gravações de YouTube, Twitch, Kick e Vimeo em cortes verticais com transcrição local, curadoria por IA e legendas queimadas. Interface em português e CLI usam o mesmo pipeline.

## Início rápido com Docker

Requisitos: Docker Desktop com containers Linux e uma chave da [Gemini API](https://aistudio.google.com/apikey). Na pasta do projeto:

```powershell
Copy-Item .env.example .env
# Edite .env e preencha GEMINI_API_KEY
docker compose up --build -d
```

Abra **http://localhost:8501**. Cole o link, escolha `small`, `medium` ou `large-v3`, informe de 1 a 10 cortes e clique em **Gerar meus cortes**. Os resultados incluem MP4, SRT, justificativa e metadados. A aba Histórico preserva os resultados entre reinicializações.

```powershell
docker compose logs -f app
docker compose down
```

O volume `whisper_cache` preserva os modelos. O vídeo original e o WAV ficam temporariamente em `input/<id>/` e são apagados ao finalizar a execução, inclusive em caso de erro ou interrupção pelo terminal. Os cortes, legendas e relatórios em `output/` permanecem disponíveis no histórico; remova execuções antigas quando precisar liberar espaço. `credentials/` guarda a autorização do canal. `docker compose down -v` também exclui o cache dos modelos. Se o processo for encerrado à força ou o computador desligar durante uma execução, pode ser necessário remover seus temporários manualmente. Falhas de limpeza são informadas no relatório.

A chave Gemini é lida exclusivamente de `GEMINI_API_KEY` no `.env`; não existe campo de chave na interface. Depois de editar o `.env`, aplique as mudanças com `docker compose up -d --force-recreate`.

O serviço é exposto apenas em `127.0.0.1`. A aplicação foi feita para uso local; para hospedagem compartilhada, adicione autenticação, isolamento por usuário e uma fila de tarefas antes de expor a porta na rede.

## Terminal

```powershell
docker compose run --rm app python -m src.main "https://www.youtube.com/watch?v=SEU_VIDEO" --clips 3 --model small
# Publicar os cortes após gerá-los, com a privacidade definida no .env:
docker compose run --rm app python -m src.main "https://www.youtube.com/watch?v=SEU_VIDEO" --clips 3 --upload
```

Sem `--upload`, o CLI somente gera os arquivos. Na interface, cada publicação exige selecionar o corte e confirmar a privacidade. O padrão é `private`.

## Instalação local — Python 3.11

Instale [Python 3.11](https://www.python.org/downloads/), [FFmpeg](https://ffmpeg.org/download.html) com filtro `subtitles`/libass e [Node.js 22](https://nodejs.org/) para os desafios JavaScript do yt-dlp. `ffmpeg`, `ffprobe` e `node` precisam estar no PATH. Instale a fonte DejaVu Sans para aparência consistente com o container.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.lock
Copy-Item .env.example .env
# Preencha GEMINI_API_KEY
.\.venv\Scripts\streamlit run src/app.py
# Ou:
.\.venv\Scripts\python -m src.main "https://youtu.be/SEU_VIDEO" --clips 3
```

Não é necessário ativar o ambiente virtual se utilizar os caminhos completos acima. Linux/macOS: use `python3.11`, `.venv/bin/python` e `cp .env.example .env`.

## Conectar ao YouTube

1. Crie um projeto no Google Cloud e habilite **YouTube Data API v3**.
2. Configure a tela de consentimento OAuth e, durante os testes, adicione sua conta aos usuários de teste.
3. Crie um **ID de cliente OAuth para aplicativo de computador (Desktop)**, baixe o JSON e salve em `credentials/client_secrets.json`.
4. Autorize o canal em um terminal local:

```powershell
.\.venv\Scripts\python auth_youtube.py
```

O navegador abre para autorização; a resposta retorna em `http://localhost:8080/`. O token é salvo em `credentials/youtube_token.json` e compartilhado com o container pelo volume. Não envie essas credenciais ao repositório.

Também é possível autorizar **no Docker, usando o navegador do mesmo computador**:

```powershell
docker compose run --rm -p 127.0.0.1:8080:8080 app python auth_youtube.py --no-browser --bind-address 0.0.0.0
```

Abra o link exibido no terminal. Para desconectar, pare os envios e remova o token; para revogar o acesso no Google, use as configurações da sua conta.

O upload usa `videos.insert` com sessão retomável e retentativas limitadas. A classificação como Shorts é feita pelo YouTube; não existe uma API separada de Shorts. Projetos sem auditoria podem ter restrições de publicação impostas pelo YouTube. Este aplicativo marca os vídeos como **não destinados a crianças**; use outro fluxo se essa classificação não for correta para seu conteúdo.

Cada envio grava `clip_XX.youtube.json`. Um recibo confirmado impede reenvios. Se houver queda de conexão ou interrupção, o recibo fica `uncertain`/`uploading`: verifique o canal no YouTube Studio. **Somente após confirmar que o vídeo não foi publicado**, remova esse recibo para habilitar uma nova tentativa. Não há garantia de retomada da mesma sessão depois de reiniciar o processo.

## Configuração

| Variável | Padrão | Finalidade |
| --- | --- | --- |
| `GEMINI_API_KEY` | vazia | Obrigatória para selecionar cortes; configurada pelo `.env` |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Modelo de curadoria com structured outputs |
| `WHISPER_MODEL` | `small` | `small`, `medium` ou `large-v3` |
| `WHISPER_LANGUAGE` | `pt` | Idioma da fala; `auto` detecta automaticamente |
| `WHISPER_DEVICE` | `cpu` | `cpu`, `cuda` ou `auto` |
| `WHISPER_COMPUTE_TYPE` | `int8` | Precisão de inferência; para GPU, normalmente `float16` |
| `WHISPER_CACHE_DIR` | `.cache/whisper` | Cache local; sobrescrito para `/app/.cache/whisper` no Compose |
| `YOUTUBE_PRIVACY` | `private` | `private`, `unlisted` ou `public` |
| `YOUTUBE_CLIENT_SECRETS` | `credentials/client_secrets.json` | Cliente OAuth Desktop |
| `YOUTUBE_TOKEN_FILE` | `credentials/youtube_token.json` | Token OAuth persistido |
| `MAX_VIDEO_MINUTES` | `180` | Limite de duração do vídeo de entrada |
| `FFMPEG_TIMEOUT_SECONDS` | `1800` | Tempo limite por extração/renderização |
| `YTDLP_COOKIES_FILE` | vazia | Arquivo Netscape de cookies para conteúdo ao qual você tem acesso |
| `EXTRA_CA_CERTS` | automática | PEM de autoridades adicionais; usa `credentials/network-ca.pem` se existir |

Os modelos Whisper são baixados no primeiro uso. `large-v3` pode exigir vários GB de memória e tempo significativo em CPU. Comece com `small`. Vídeos ao vivo, playlists completas e vídeos com menos de 25 segundos não são processados. Downloads são limitados a 1080p.

### GPU opcional

O Compose contém a reserva NVIDIA comentada. Habilitá-la **não basta**: a imagem padrão usa CPU. Para GPU, adapte o Dockerfile para uma base com **CUDA 12, cuDNN 9 e Python 3.11**, instale as mesmas dependências, configure o NVIDIA Container Toolkit no host, habilite a reserva e use `WHISPER_DEVICE=cuda` / `WHISPER_COMPUTE_TYPE=float16`. A renderização continua usando `libx264` em CPU. Consulte a matriz de compatibilidade do faster-whisper/CTranslate2 antes de trocar a base.

## Organização

```text
src/
  app.py                 Interface Streamlit
  main.py                CLI (python -m src.main)
  config.py              Configuração e validação de ambiente
  models.py              Contratos Pydantic
  pipeline.py            Orquestração, progresso e relatórios
  downloader.py          yt-dlp + validação da origem
  transcriber.py         faster-whisper, VAD e palavras com timestamps
  curator.py             Gemini, janelas de contexto e seleção sem sobreposição
  editor.py              SRT relativo ao corte + FFmpeg 1080×1920
  media.py               FFprobe, extração de áudio e timeouts
  storage.py             Escrita atômica de JSON
  publishers/
    youtube.py           OAuth, upload retomável e recibos
    tiktok.py            Interface de extensão da Content Posting API
auth_youtube.py          Autorização inicial por loopback OAuth
input/<id>/              Vídeo original e WAV temporários, apagados ao finalizar
output/<id>/             MP4, SRT, transcript.json, selection.json, manifest.json
```

As legendas usam timestamps de palavras, agrupadas em até seis palavras/2,5 segundos, com sincronização relativa ao corte. O vídeo é redimensionado e recortado ao centro para 9:16: não há rastreamento facial. As fontes e o libass estão incluídos no Dockerfile.

Transcrições longas são divididas em janelas com sobreposição de contexto. A seleção final ordena por potencial de retenção e remove sobreposições e tempos inválidos. A qualidade editorial depende da fala e do Gemini; a pontuação é uma estimativa do modelo. Se houver menos trechos válidos que o solicitado, o relatório informa a quantidade obtida.

A transcrição roda localmente; seu texto é enviado à API Gemini para a curadoria. O vídeo somente é enviado ao YouTube quando o upload é solicitado. Use fontes que você tenha autorização para processar/publicar.

### Erro de certificado HTTPS (Fortinet, proxy ou antivírus)

Se aparecer `CERTIFICATE_VERIFY_FAILED`, a rede pode usar uma autoridade reconhecida pelo Windows, mas ausente no container. No Windows, execute na pasta do projeto:

```powershell
.\scripts\export-network-ca.ps1
docker compose up --build -d --force-recreate
```

O script primeiro valida o HTTPS com o Windows e confirma a raiz no repositório de autoridades confiáveis; depois exporta somente os certificados públicos da cadeia para `credentials/network-ca.pem`. Nenhuma chave privada é exportada. Esse arquivo é local, ignorado pelo Git e compartilhado com o container pelo volume existente. A aplicação combina essas autoridades com o bundle padrão e mantém a validação de certificados ativa, tanto para downloads quanto para APIs.

Em outros sistemas, forneça o PEM da autoridade confiável da sua rede em `EXTRA_CA_CERTS`. Não coloque certificados de máquinas/rede no repositório. Consulte a [documentação de autoridades certificadoras do Docker](https://docs.docker.com/engine/network/ca-certs/).

Se a conexão HTTPS passar e o servidor responder **HTTP 403**, confira a política de acesso da rede e a disponibilidade do vídeo. Uma página de bloqueio de proxy/firewall exige revisão pela TI; corrigir o certificado não libera sites bloqueados por política.

TikTok é uma extensão deliberadamente não implementada: o módulo lança `NotImplementedError`, sem simular uma publicação. Para integrar, implemente o protocolo `TikTokPublisher` com a API oficial e suas credenciais/aprovações.

## Testes e dependências

```powershell
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\ruff check .
```

Os testes de unidade usam respostas simuladas para serviços externos. O teste de integração gera um vídeo sintético, renderiza um corte de 25s e inspeciona dimensões, codec, duração, áudio e SRT; ele é ignorado quando FFmpeg/FFprobe estão ausentes. Não publica vídeos nem consome Gemini.

`requirements.lock` fixa as dependências usadas pelo Docker. `requirements.txt` define os intervalos para atualização. Para regenerar o lock com [uv](https://docs.astral.sh/uv/):

```powershell
uv pip compile requirements.txt --python-version 3.11 --universal --output-file requirements.lock
```

Sites de vídeo podem mudar sua extração. Em caso de erro de download, atualize o yt-dlp dentro dos limites do projeto, regenere o lock e reconstrua a imagem. Alguns vídeos exigem login, possuem restrições regionais ou não permitem extração. A aplicação não remove DRM.

## Referências de integração

- [Structured outputs da Gemini API](https://ai.google.dev/gemini-api/docs/structured-output)
- [faster-whisper: instalação, VAD, word timestamps e GPU](https://github.com/SYSTRAN/faster-whisper)
- [yt-dlp: formatos, sites e runtimes JavaScript](https://github.com/yt-dlp/yt-dlp)
- [YouTube: upload de vídeo](https://developers.google.com/youtube/v3/guides/uploading_a_video)
- [YouTube: videos.insert](https://developers.google.com/youtube/v3/docs/videos/insert)
