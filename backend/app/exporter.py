from __future__ import annotations

import csv
import io
import re
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .config import AVAILABLE_MODELS
from .llm_clients import get_model_config
from .storage import build_comparison_matrix, list_evaluations
from .test_cases import TEST_CASES

HEADER_FILL = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
SUBHEADER_FILL = PatternFill(start_color="EFF6FF", end_color="EFF6FF", fill_type="solid")
TOTAL_FILL = PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid")
HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
BOLD_FONT = Font(name="Calibri", size=11, bold=True, color="111827")
REGULAR_FONT = Font(name="Calibri", size=11, color="111827")
THIN_SIDE = Side(style="thin", color="CBD5E1")
CELL_BORDER = Border(left=THIN_SIDE, right=THIN_SIDE, top=THIN_SIDE, bottom=THIN_SIDE)


def _safe_filename(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9._-]+", "_", name).strip("_")


def _safe_sheet_title(name: str) -> str:
    cleaned = re.sub(r"[\[\]:*?/\\]", "_", name)
    return cleaned[:31]


def _auto_fit_columns(ws, max_width: int = 44) -> None:
    for col_idx in range(1, ws.max_column + 1):
        max_len = 10
        for row_idx in range(1, ws.max_row + 1):
            val = ws.cell(row=row_idx, column=col_idx).value
            if val is not None:
                line_max = max(len(line) for line in str(val).splitlines() or [""])
                max_len = max(max_len, line_max)
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max_len + 3, max_width)


def _get_latest_by_case(model_id: str) -> dict[int, Any]:
    records = list_evaluations(model_id=model_id)
    latest: dict[int, Any] = {}
    for rec in records:
        if rec.case_id not in latest:
            latest[rec.case_id] = rec
    return latest


def _populate_model_sheet(ws, model_cfg: dict[str, Any]) -> None:
    latest = _get_latest_by_case(model_cfg["id"])

    ws.append([f"Таблица оценивания модели: {model_cfg['name']} ({model_cfg['params']})"])
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=12)
    title_cell = ws.cell(row=1, column=1)
    title_cell.font = Font(name="Calibri", size=13, bold=True, color="1E3A8A")
    title_cell.alignment = Alignment(vertical="center")
    ws.row_dimensions[1].height = 24

    headers = [
        "Кейс",
        "Название кейса",
        "Критерий 1 (0–2)",
        "Критерий 2 (0–2)",
        "Критерий 3 (0–2)",
        "Критерий 4 (0–2)",
        "Критерий 5 (0–2)",
        "Итого (/10)",
        "Рус. язык (/5)",
        "Крит. ошибки",
        "Ср. ответ (сек)",
        "Диалог (мин)",
        "Файлы",
        "Комментарий",
    ]
    ws.unmerge_cells(start_row=1, start_column=1, end_row=1, end_column=12)
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headers))
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        c = ws.cell(row=2, column=col_idx)
        c.fill = HEADER_FILL
        c.font = HEADER_FONT
        c.border = CELL_BORDER
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[2].height = 28

    total_sum = 0
    completed = 0
    latencies: list[float] = []
    dialogues: list[float] = []
    russians: list[int] = []
    crit_total = 0

    for case in TEST_CASES:
        rec = latest.get(case["id"])
        if rec:
            scores = rec.checklist_scores
            row_data = [
                f"Кейс {case['id']}",
                case["title"],
                scores[0],
                scores[1],
                scores[2],
                scores[3],
                scores[4],
                rec.total_score,
                rec.russian_quality,
                rec.critical_errors,
                rec.avg_latency_sec,
                rec.dialogue_minutes,
                ", ".join(rec.attached_filenames) if rec.attached_filenames else "—",
                rec.comment or "—",
            ]
            total_sum += rec.total_score
            completed += 1
            latencies.append(rec.avg_latency_sec)
            dialogues.append(rec.dialogue_minutes)
            russians.append(rec.russian_quality)
            crit_total += rec.critical_errors
        else:
            row_data = [
                f"Кейс {case['id']}",
                case["title"],
                "—",
                "—",
                "—",
                "—",
                "—",
                "—",
                "—",
                "—",
                "—",
                "—",
                "—",
                "Не пройден",
            ]
        ws.append(row_data)
        r_idx = ws.max_row
        for c_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=r_idx, column=c_idx)
            cell.font = REGULAR_FONT
            cell.border = CELL_BORDER
            if c_idx in (1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12):
                cell.alignment = Alignment(horizontal="center", vertical="center")
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)

    summary_row = [
        "ИТОГО",
        f"Пройдено кейсов: {completed} из 5",
        "",
        "",
        "",
        "",
        "",
        f"{total_sum} / 50",
        round(sum(russians) / len(russians), 2) if russians else "—",
        crit_total,
        round(sum(latencies) / len(latencies), 2) if latencies else "—",
        round(sum(dialogues) / len(dialogues), 2) if dialogues else "—",
        "",
        "Рекомендована"
        if (completed == 5 and total_sum >= 38 and crit_total == 0)
        else "Не завершено / ниже порога",
    ]
    ws.append(summary_row)
    sum_idx = ws.max_row
    for c_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=sum_idx, column=c_idx)
        cell.fill = TOTAL_FILL
        cell.font = BOLD_FONT
        cell.border = CELL_BORDER
        cell.alignment = Alignment(
            horizontal="center" if c_idx in (1, 8, 9, 10, 11, 12) else "left",
            vertical="center",
            wrap_text=True,
        )

    ws.append([])
    ws.append(["Расшифровка критериев чек-листов по кейсам:"])
    ws.cell(row=ws.max_row, column=1).font = BOLD_FONT
    for case in TEST_CASES:
        ws.append([f"Кейс {case['id']}:", " | ".join(f"{i+1}) {t}" for i, t in enumerate(case["checklist"]))])
        ws.merge_cells(start_row=ws.max_row, start_column=2, end_row=ws.max_row, end_column=len(headers))
        ws.cell(row=ws.max_row, column=1).font = BOLD_FONT
        ws.cell(row=ws.max_row, column=2).font = REGULAR_FONT
        ws.cell(row=ws.max_row, column=2).alignment = Alignment(wrap_text=True)

    _auto_fit_columns(ws)


def export_model_csv_bytes(model_id: str) -> tuple[str, bytes]:
    model_cfg = get_model_config(model_id)
    latest = _get_latest_by_case(model_id)

    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";")
    writer.writerow(
        [
            "Модель",
            "Кейс",
            "Название кейса",
            "Критерий 1 (0-2)",
            "Критерий 2 (0-2)",
            "Критерий 3 (0-2)",
            "Критерий 4 (0-2)",
            "Критерий 5 (0-2)",
            "Итого (/10)",
            "Русский язык (/5)",
            "Крит. ошибки",
            "Ср. ответ (сек)",
            "Диалог (мин)",
            "Файлы",
            "Комментарий",
        ]
    )
    for case in TEST_CASES:
        rec = latest.get(case["id"])
        if rec:
            s = rec.checklist_scores
            writer.writerow(
                [
                    model_cfg["name"],
                    f"Кейс {case['id']}",
                    case["title"],
                    s[0],
                    s[1],
                    s[2],
                    s[3],
                    s[4],
                    rec.total_score,
                    rec.russian_quality,
                    rec.critical_errors,
                    rec.avg_latency_sec,
                    rec.dialogue_minutes,
                    ", ".join(rec.attached_filenames),
                    rec.comment,
                ]
            )
        else:
            writer.writerow(
                [
                    model_cfg["name"],
                    f"Кейс {case['id']}",
                    case["title"],
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "Не пройден",
                ]
            )

    filename = f"evaluation_{_safe_filename(model_id)}.csv"
    return filename, ("\ufeff" + buf.getvalue()).encode("utf-8")


def export_model_xlsx_bytes(model_id: str) -> tuple[str, bytes]:
    model_cfg = get_model_config(model_id)
    wb = Workbook()
    ws = wb.active
    ws.title = _safe_sheet_title(model_cfg["name"])
    _populate_model_sheet(ws, model_cfg)

    buf = io.BytesIO()
    wb.save(buf)
    filename = f"evaluation_{_safe_filename(model_id)}.xlsx"
    return filename, buf.getvalue()


def export_full_matrix_xlsx_bytes() -> tuple[str, bytes]:
    matrix = build_comparison_matrix()
    wb = Workbook()
    ws = wb.active
    ws.title = "Сводная матрица"

    headers = [
        "Модель",
        "Провайдер",
        "Параметры",
        "Кейс 1 (/10)",
        "Кейс 2 (/10)",
        "Кейс 3 (/10)",
        "Кейс 4 (/10)",
        "Кейс 5 (/10)",
        "Итого (/50)",
        "Пройдено кейсов",
        "Ср. ответ (сек)",
        "Диалог (мин)",
        "Рус. язык (/5)",
        "Крит. ошибки",
        "Порог (>=38)",
    ]
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        c = ws.cell(row=1, column=col_idx)
        c.fill = HEADER_FILL
        c.font = HEADER_FONT
        c.border = CELL_BORDER
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[1].height = 28

    for row in matrix["models"]:
        cs = row["case_scores"]
        is_winner = matrix.get("recommended_model_id") == row["model_id"]
        ws.append(
            [
                row["name"],
                row["provider"],
                row["params"],
                cs.get("1") if cs.get("1") is not None else "—",
                cs.get("2") if cs.get("2") is not None else "—",
                cs.get("3") if cs.get("3") is not None else "—",
                cs.get("4") if cs.get("4") is not None else "—",
                cs.get("5") if cs.get("5") is not None else "—",
                row["total_score"],
                f"{row['completed_cases']}/5",
                row["avg_latency_sec"] if row["avg_latency_sec"] is not None else "—",
                row["avg_dialogue_minutes"] if row["avg_dialogue_minutes"] is not None else "—",
                row["avg_russian_quality"] if row["avg_russian_quality"] is not None else "—",
                row["total_critical_errors"],
                "Да" if row["passes_threshold"] else "Нет",
            ]
        )
        r_idx = ws.max_row
        for c_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=r_idx, column=c_idx)
            cell.font = BOLD_FONT if is_winner else REGULAR_FONT
            cell.border = CELL_BORDER
            if is_winner:
                cell.fill = TOTAL_FILL
            cell.alignment = Alignment(
                horizontal="left" if c_idx in (1, 2) else "center",
                vertical="center",
            )

    _auto_fit_columns(ws)

    for model_cfg in AVAILABLE_MODELS:
        m_ws = wb.create_sheet(title=_safe_sheet_title(model_cfg["name"]))
        _populate_model_sheet(m_ws, model_cfg)

    buf = io.BytesIO()
    wb.save(buf)
    return "llm_benchmark_full_report.xlsx", buf.getvalue()
