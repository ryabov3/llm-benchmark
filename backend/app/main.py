from __future__ import annotations

import csv
import io
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from .config import AVAILABLE_MODELS, SYSTEM_PROMPT, settings
from .exporter import (
    export_full_matrix_xlsx_bytes,
    export_model_csv_bytes,
    export_model_xlsx_bytes,
)
from .file_parser import parse_file_bytes, parse_local_file
from .llm_clients import (
    generate_chat_reply,
    get_model_config,
    list_ollama_installed_tags,
    pull_ollama_model,
)
from .schemas import (
    AttachedFileContext,
    ChatRequest,
    ChatResponse,
    EvaluationCreate,
    EvaluationRecord,
    PullModelRequest,
)
from .storage import (
    build_comparison_matrix,
    delete_evaluation,
    init_db,
    list_evaluations,
    save_evaluation,
)
from .test_cases import TEST_CASES, get_test_case


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="LLM Benchmark — ИИ-ассистент подготовки ТЗ",
    version="1.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
async def health() -> dict[str, Any]:
    ollama_online, installed = await list_ollama_installed_tags()
    return {
        "status": "ok",
        "ollama_online": ollama_online,
        "ollama_installed_models": sorted(installed),
        "gigachat_configured": bool(settings.gigachat_credentials),
        "gigachat_model": settings.gigachat_model,
    }


@app.get("/api/models")
async def get_models() -> dict[str, Any]:
    ollama_online, installed = await list_ollama_installed_tags()
    enriched: list[dict[str, Any]] = []
    for item in AVAILABLE_MODELS:
        entry = dict(item)
        if item["provider"] == "ollama":
            entry["available"] = ollama_online and (item["model_tag"] in installed)
            entry["status"] = (
                "ready"
                if entry["available"]
                else ("not_pulled" if ollama_online else "ollama_offline")
            )
        else:
            entry["model_tag"] = settings.gigachat_model
            entry["available"] = bool(settings.gigachat_credentials)
            entry["status"] = "ready" if entry["available"] else "missing_key"
        enriched.append(entry)
    return {
        "ollama_online": ollama_online,
        "default_temperature": settings.default_temperature,
        "system_prompt": SYSTEM_PROMPT,
        "models": enriched,
    }


@app.post("/api/models/pull")
async def pull_model(req: PullModelRequest) -> dict[str, Any]:
    try:
        cfg = get_model_config(req.model_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    if cfg["provider"] != "ollama":
        raise HTTPException(
            status_code=400, detail="Загрузка поддерживается только для моделей Ollama."
        )
    try:
        result = await pull_ollama_model(cfg["model_tag"])
        return {"status": "pulled", "model_tag": cfg["model_tag"], "details": result}
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Не удалось скачать модель {cfg['model_tag']} в Ollama: {exc}",
        ) from exc


@app.get("/api/cases")
async def get_cases() -> list[dict[str, Any]]:
    return TEST_CASES


@app.post("/api/cases/{case_id}/sample-files", response_model=list[AttachedFileContext])
async def load_case_sample_files(case_id: int) -> list[AttachedFileContext]:
    try:
        case = get_test_case(case_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    base_dir = Path(settings.sample_files_dir)
    parsed: list[AttachedFileContext] = []
    for file_meta in case.get("sample_files", []):
        file_path = base_dir / file_meta["folder"] / file_meta["filename"]
        try:
            parsed.append(parse_local_file(file_path))
        except Exception as exc:
            raise HTTPException(
                status_code=500,
                detail=f"Ошибка чтения штатного файла '{file_meta['filename']}': {exc}",
            ) from exc
    return parsed


@app.post("/api/files/parse", response_model=list[AttachedFileContext])
async def parse_uploaded_files(
    files: list[UploadFile] = File(...),
) -> list[AttachedFileContext]:
    parsed: list[AttachedFileContext] = []
    for upload in files:
        raw = await upload.read()
        try:
            parsed.append(parse_file_bytes(upload.filename or "file.txt", raw))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(
                status_code=500,
                detail=f"Не удалось разобрать файл '{upload.filename}': {exc}",
            ) from exc
    return parsed


@app.post("/api/chat", response_model=ChatResponse)
async def chat_endpoint(req: ChatRequest) -> ChatResponse:
    if not req.messages:
        raise HTTPException(status_code=400, detail="Список сообщений не может быть пустым.")
    try:
        return await generate_chat_reply(
            model_id=req.model_id,
            messages=req.messages,
            files=req.files,
            temperature=req.temperature,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/evaluations", response_model=list[EvaluationRecord])
async def get_evaluations(
    model_id: str | None = None,
    case_id: int | None = None,
) -> list[EvaluationRecord]:
    return list_evaluations(model_id=model_id, case_id=case_id)


@app.post("/api/evaluations", response_model=EvaluationRecord)
async def create_evaluation(req: EvaluationCreate) -> EvaluationRecord:
    try:
        get_model_config(req.model_id)
        get_test_case(req.case_id)
        return save_evaluation(req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/api/evaluations/{eval_id}")
async def remove_evaluation(eval_id: int) -> dict[str, Any]:
    deleted = delete_evaluation(eval_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Оценка не найдена.")
    return {"deleted": True, "id": eval_id}


@app.get("/api/evaluations/export/{model_id}.csv")
async def export_single_model_csv(model_id: str) -> StreamingResponse:
    try:
        filename, data = export_model_csv_bytes(model_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return StreamingResponse(
        io.BytesIO(data),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/evaluations/export/{model_id}.xlsx")
async def export_single_model_xlsx(model_id: str) -> StreamingResponse:
    try:
        filename, data = export_model_xlsx_bytes(model_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return StreamingResponse(
        io.BytesIO(data),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/matrix")
async def get_matrix() -> dict[str, Any]:
    return build_comparison_matrix()


@app.get("/api/matrix/export.xlsx")
async def export_matrix_xlsx() -> StreamingResponse:
    filename, data = export_full_matrix_xlsx_bytes()
    return StreamingResponse(
        io.BytesIO(data),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/matrix/export.csv")
async def export_matrix_csv() -> StreamingResponse:
    matrix = build_comparison_matrix()
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";")
    writer.writerow(
        [
            "Модель",
            "Провайдер",
            "Параметры",
            "Кейс 1 (/10)",
            "Кейс 2 (/10)",
            "Кейс 3 (/10)",
            "Кейс 4 (/10)",
            "Кейс 5 (/10)",
            "Итого (/50)",
            "Ср. время ответа (сек)",
            "Ср. время диалога (мин)",
            "Русский язык (/5)",
            "Крит. ошибки",
            "Проходит порог (>=38)",
        ]
    )
    for row in matrix["models"]:
        cs = row["case_scores"]
        writer.writerow(
            [
                row["name"],
                row["provider"],
                row["params"],
                cs.get("1", ""),
                cs.get("2", ""),
                cs.get("3", ""),
                cs.get("4", ""),
                cs.get("5", ""),
                row["total_score"],
                row["avg_latency_sec"] if row["avg_latency_sec"] is not None else "",
                row["avg_dialogue_minutes"] if row["avg_dialogue_minutes"] is not None else "",
                row["avg_russian_quality"] if row["avg_russian_quality"] is not None else "",
                row["total_critical_errors"],
                "Да" if row["passes_threshold"] else "Нет",
            ]
        )

    csv_bytes = ("\ufeff" + buf.getvalue()).encode("utf-8")
    return StreamingResponse(
        io.BytesIO(csv_bytes),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="llm_comparison_matrix.csv"'
        },
    )
