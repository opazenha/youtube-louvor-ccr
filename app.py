#!/usr/bin/env python3
import os
import threading
import uuid
from flask import Flask, render_template, request, send_file, jsonify

# Reuse existing logic from the CLI module
from youtube_mp3 import (
    get_video_info,
    sanitize_filename,
    download_audio,
    logger,
)

app = Flask(__name__)

DOWNLOADS_DIR = os.path.join(os.getcwd(), "downloads")

# In-memory job store (simples para uma instância)
jobs = {}
jobs_lock = threading.Lock()
job_semaphore = threading.Semaphore(1)  # limita a 1 download por vez (opcional)

def _update_job(job_id, **kwargs):
    with jobs_lock:
        if job_id in jobs:
            jobs[job_id].update(kwargs)
        return jobs.get(job_id)


@app.get("/")
def index():
    return render_template("index.html", message=None)


# ----------------------
# Fluxo assíncrono básico
# ----------------------

def _job_worker(job_id: str, url: str):
    # Garante apenas 1 download por vez (altere conforme necessário)
    with job_semaphore:
        try:
            _update_job(job_id, status="processando", message="Obtendo informações do vídeo...")

            info = get_video_info(url)
            if not info:
                _update_job(job_id, status="erro", success=False, message="Não foi possível obter informações do vídeo. Verifique a URL.")
                return

            title = info.get("title") or f"youtube_video_{info.get('id', 'desconhecido')}"
            sanitized = sanitize_filename(title)
            filename = f"{sanitized}.mp3"
            os.makedirs(DOWNLOADS_DIR, exist_ok=True)
            output_path = os.path.join(DOWNLOADS_DIR, filename)

            _update_job(job_id, message="Verificando arquivo existente...", filename=filename)

            if os.path.exists(output_path):
                _update_job(job_id, status="concluido", success=True, message="Arquivo pronto para download.", output_path=output_path)
                return

            _update_job(job_id, message="Baixando áudio (pode levar alguns minutos)...")
            ok = download_audio(url, DOWNLOADS_DIR)
            if not ok:
                _update_job(job_id, status="erro", success=False, message="Falha no download. Verifique se yt-dlp e ffmpeg estão instalados.")
                return

            if os.path.exists(output_path):
                _update_job(job_id, status="concluido", success=True, message="Concluído! Pronto para baixar.", output_path=output_path)
            else:
                _update_job(job_id, status="erro", success=False, message="Download finalizado, mas o arquivo não foi encontrado.")
        except Exception as e:
            logger.exception("Erro ao processar tarefa")
            _update_job(job_id, status="erro", success=False, message=f"Erro: {str(e)}")


@app.post("/api/start")
def api_start():
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or request.form.get("url") or "").strip()
    if not url or not (url.startswith("http://") or url.startswith("https://")):
        return jsonify({"error": "URL inválida."}), 400

    job_id = uuid.uuid4().hex[:8]
    with jobs_lock:
        jobs[job_id] = {
            "id": job_id,
            "url": url,
            "status": "iniciado",
            "message": "Iniciando...",
            "success": False,
            "filename": None,
        }

    t = threading.Thread(target=_job_worker, args=(job_id, url), daemon=True)
    t.start()
    return jsonify({"job_id": job_id})


@app.get("/api/status/<job_id>")
def api_status(job_id: str):
    with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            return jsonify({"error": "Tarefa não encontrada."}), 404
        # Não exponha caminhos internos pelo status público
        public = {k: v for k, v in job.items() if k not in {"output_path"}}
        # Marque done com base em estados finais
        public["done"] = public.get("status") in {"concluido", "erro"}
        return jsonify(public)


@app.get("/api/download/<job_id>")
def api_download(job_id: str):
    with jobs_lock:
        job = jobs.get(job_id)
        if not job or not job.get("success"):
            return jsonify({"error": "Arquivo não disponível."}), 404
        output_path = job.get("output_path")
        filename = job.get("filename") or (os.path.basename(output_path) if output_path else "audio.mp3")
    if not output_path or not os.path.exists(output_path):
        return jsonify({"error": "Arquivo não encontrado no servidor."}), 404
    response = send_file(output_path, as_attachment=True, download_name=filename)
    def _cleanup():
        try:
            if os.path.exists(output_path):
                os.remove(output_path)
        except Exception:
            pass
        # Remova a tarefa do armazenamento em memória após limpeza
        with jobs_lock:
            jobs.pop(job_id, None)
    response.call_on_close(_cleanup)
    return response


@app.post("/download")
def download():
    url = (request.form.get("url") or "").strip()
    if not url or not (url.startswith("http://") or url.startswith("https://")):
        return render_template("index.html", message="Por favor, insira uma URL válida do YouTube.")

    try:
        # Predict output filename consistent with yt-dlp template
        info = get_video_info(url)
        if not info:
            return render_template(
                "index.html",
                message="Não foi possível obter informações do vídeo. Verifique a URL e tente novamente.",
            )

        title = info.get("title") or f"youtube_video_{info.get('id', 'unknown')}"
        sanitized = sanitize_filename(title)
        filename = f"{sanitized}.mp3"

        os.makedirs(DOWNLOADS_DIR, exist_ok=True)
        output_path = os.path.join(DOWNLOADS_DIR, filename)

        # Download only if not already present
        if not os.path.exists(output_path):
            success = download_audio(url, DOWNLOADS_DIR)
            if not success:
                return render_template(
                    "index.html",
                    message=(
                        "Falha no download. Verifique se yt-dlp e ffmpeg estão instalados e tente novamente."
                    ),
                )

        # Serve the file directly as an attachment
        if os.path.exists(output_path):
            response = send_file(output_path, as_attachment=True, download_name=filename)
            def _cleanup_sync():
                try:
                    if os.path.exists(output_path):
                        os.remove(output_path)
                except Exception:
                    pass
            response.call_on_close(_cleanup_sync)
            return response
        else:
            return render_template(
                "index.html",
                message="Download finalizado, mas o arquivo MP3 não foi encontrado.",
            )

    except Exception as e:
        logger.exception("Erro ao processar solicitação de download")
        return render_template("index.html", message=f"Erro: {str(e)}")


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


if __name__ == "__main__":
    # Run the development server
    app.run(host="0.0.0.0", port=5000, debug=False)
