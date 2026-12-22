import json
import sys
from dataclasses import replace
from pathlib import Path

# Streamlit executes this file as a script, including outside the project directory.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st

from src.config import PRIVACIES, WHISPER_MODELS, Settings
from src.models import Clip
from src.pipeline import JobError, list_jobs, read_manifest, run_pipeline
from src.publishers.youtube import upload_video

st.set_page_config(page_title="Auto Shorts • Studio", page_icon="✂️", layout="wide")
st.markdown(
    """
<style>
.block-container {max-width:1280px;padding-top:2.5rem;padding-bottom:3rem}
[data-testid="stSidebar"] {border-right:1px solid #263040}
.eyebrow {color:#adff45;font:600 12px monospace;letter-spacing:3px;margin-bottom:14px}
.hero {font-size:clamp(32px,4vw,54px);font-weight:750;letter-spacing:-2px;line-height:1.08}
.hero span {color:#adff45}
.intro {color:#9ba9bd;max-width:700px;font-size:17px;margin:16px 0 28px}
.steps {border:1px solid #293243;border-radius:12px;padding:18px;color:#c1cbd9;
background:#111722;font-size:14px;margin:24px 0}
[data-testid="stMetric"] {background:#151c27;border:1px solid #263040;
padding:16px;border-radius:12px}
.stButton>button[kind="primary"] {font-weight:700;color:#10160b}
</style>
""",
    unsafe_allow_html=True,
)

try:
    base = Settings.load()
except (ValueError, OSError) as exc:
    st.error(f"Revise a configuração .env: {exc}")
    st.stop()

with st.sidebar:
    st.markdown("### ✂️ Auto Shorts")
    st.caption("P I P E L I N E  /  S T U D I O")
    st.divider()
    st.markdown("**Configuração do estúdio**")
    model = st.selectbox(
        "Modelo Whisper",
        WHISPER_MODELS,
        index=WHISPER_MODELS.index(base.whisper_model),
        help="Modelos maiores usam mais memória e tempo.",
    )
    count = st.slider("Quantidade de cortes", 1, 10, 3)
    st.caption("25–60 segundos por corte • 1080 × 1920")
    st.divider()
    key = st.text_input(
        "Chave Gemini (opcional)", type="password", help="Se vazio, usa GEMINI_API_KEY do .env."
    )
    st.caption(
        "Chave Gemini informada" if key or base.gemini_api_key else "Configure sua chave Gemini"
    )
    st.caption(f"Modelo de curadoria: {base.gemini_model}")
    st.divider()
    st.markdown("**Publicação no YouTube**")
    privacy = st.selectbox("Privacidade", PRIVACIES, index=PRIVACIES.index(base.privacy))
    st.caption(
        "OAuth disponível"
        if base.token_file.exists()
        else "Para conectar o canal, execute `python auth_youtube.py` no terminal."
    )
    st.caption(f"Whisper: {base.device} / {base.compute_type}")

settings = replace(base, whisper_model=model, gemini_api_key=key or base.gemini_api_key)
st.markdown('<div class="eyebrow">DO VÍDEO LONGO AO PRÓXIMO SHORT</div>', unsafe_allow_html=True)
st.markdown(
    '<div class="hero">Grandes conversas.<br><span>Cortes que ficam.</span></div>',
    unsafe_allow_html=True,
)
st.markdown(
    '<div class="intro">Encontre os melhores momentos com IA e transforme cada um '
    "em um vídeo vertical, legendado e pronto para publicar.</div>",
    unsafe_allow_html=True,
)

studio, library = st.tabs(["✦ Criar cortes", "▤ Histórico de execuções"])


def show_job(folder: Path):
    try:
        manifest = read_manifest(folder)
    except (OSError, json.JSONDecodeError):
        st.error("Não foi possível ler esta execução.")
        return
    st.subheader(manifest["source"].get("title", "Sua execução"))
    status_label = {
        "completed": "Concluído",
        "running": "Em andamento",
        "failed": "Falhou",
        "interrupted": "Interrompido",
    }.get(manifest["status"], manifest["status"])
    st.caption(f"{manifest['id']} • {status_label}")
    if manifest.get("error"):
        st.error(manifest["error"])
    for warning in manifest.get("warnings", []):
        st.warning(warning)
    if manifest["status"] == "running":
        st.info("Execução iniciada. Se o processo foi interrompido, inicie uma nova execução.")
    clips = manifest.get("clips", [])
    if clips:
        a, b, c = st.columns(3)
        a.metric("Cortes prontos", len(clips))
        b.metric("Formato", "9:16")
        c.metric("Resolução", "1080p")
        st.write("")
    for index, item in enumerate(clips, 1):
        clip = Clip.model_validate(item)
        with st.container(border=True):
            left, right = st.columns([1, 1.7], gap="large")
            video = folder / item["video"]
            with left:
                if video.is_file():
                    st.video(str(video))
                else:
                    st.warning("MP4 removido do disco.")
            with right:
                st.caption(
                    f"CORTE {index:02}  •  {clip.end - clip.start:.0f}s  •  "
                    f"RETENÇÃO ESTIMADA {clip.score}/100"
                )
                st.subheader(clip.title)
                st.write(clip.caption)
                st.caption(" ".join(clip.hashtags))
                with st.expander("Por que este momento?"):
                    st.write(clip.reason)
                    st.caption(f"Original: {clip.start:.2f}s → {clip.end:.2f}s")
                button_key = f"{folder.name}_{index}_{st.session_state.get('view_context', '')}"
                if video.is_file():
                    with video.open("rb") as data:
                        st.download_button(
                            "↓ Baixar MP4",
                            data,
                            file_name=video.name,
                            mime="video/mp4",
                            key="mp4_" + button_key,
                        )
                    srt = folder / item["subtitles"]
                    if srt.is_file():
                        st.download_button(
                            "↓ Legendas SRT",
                            srt.read_bytes(),
                            file_name=srt.name,
                            key="srt_" + button_key,
                        )
                    confirmed = st.checkbox(
                        f"Publicar este corte como {privacy}; conteúdo não destinado a crianças",
                        key="confirm_" + button_key,
                    )
                    if st.button(
                        "↗ Publicar no YouTube",
                        key="yt_" + button_key,
                        disabled=not (confirmed and base.token_file.is_file()),
                    ):
                        try:
                            with st.spinner("Enviando ao YouTube…"):
                                receipt = upload_video(video, clip, settings, privacy=privacy)
                            st.success(f"Enviado como {receipt['privacy']}.")
                            st.link_button("Abrir no YouTube", receipt["url"])
                        except Exception as exc:
                            st.error(
                                str(exc).replace(settings.gemini_api_key or "\x00", "[oculta]")
                            )
                    receipt_file = video.with_suffix(".youtube.json")
                    if receipt_file.exists():
                        try:
                            receipt = json.loads(receipt_file.read_text(encoding="utf-8"))
                            if receipt.get("url"):
                                st.link_button("Ver publicação existente", receipt["url"])
                        except (OSError, json.JSONDecodeError):
                            st.caption("Recibo de publicação indisponível.")
    st.download_button(
        "↓ Relatório JSON",
        json.dumps(manifest, ensure_ascii=False, indent=2),
        file_name=f"{folder.name}.json",
        mime="application/json",
        key=f"report_{folder.name}_{st.session_state.get('view_context', '')}",
    )


with studio:
    st.markdown(
        '<div class="steps">01 / Download &nbsp; → &nbsp; 02 / Transcrição '
        "&nbsp; → &nbsp; 03 / Curadoria IA &nbsp; → &nbsp; 04 / Renderização</div>",
        unsafe_allow_html=True,
    )
    with st.form("create"):
        url = st.text_input("Link do vídeo", placeholder="https://www.youtube.com/watch?v=…")
        st.caption("YouTube · Twitch · Kick · Vimeo — use uma gravação com pelo menos 25 segundos.")
        submitted = st.form_submit_button("✦ Gerar meus cortes", type="primary", width="stretch")
    if submitted:
        bar = st.progress(0)
        with st.status("Iniciando pipeline…", expanded=True) as status:

            def update(message, value):
                status.update(label=message)
                bar.progress(value)

            try:
                result = run_pipeline(url, count, settings, progress=update)
                st.session_state["current_job"] = str(result)
                status.update(label="Cortes prontos!", state="complete", expanded=False)
            except JobError as exc:
                st.session_state["current_job"] = str(exc.folder)
                status.update(label="A execução encontrou um erro", state="error")
                st.error(str(exc))
            except Exception as exc:
                status.update(label="Não foi possível iniciar", state="error")
                st.error(str(exc))
    if st.session_state.get("current_job"):
        st.session_state["view_context"] = "studio"
        show_job(Path(st.session_state["current_job"]))
    else:
        st.info(
            "Cole um link para começar. O primeiro uso pode levar alguns minutos para baixar "
            "o modelo de transcrição. Os arquivos ficam salvos neste computador."
        )

with library:
    jobs = list_jobs(base)
    if not jobs:
        st.info("Seus cortes e relatórios vão aparecer aqui após a primeira execução.")
    else:
        selected = st.selectbox("Execução", jobs, format_func=lambda p: p.parent.name)
        st.session_state["view_context"] = "library"
        show_job(selected.parent)

st.divider()
st.caption("AUTO SHORTS PIPELINE  /  Transcrição local · Curadoria Gemini · Renderização FFmpeg")
