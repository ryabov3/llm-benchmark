import React, { useState } from "react";
import {
  getMatrixExportUrl,
  getMatrixXlsxExportUrl,
  getModelCsvExportUrl,
  getModelXlsxExportUrl,
} from "../api.js";
import { downloadDialogueTxt } from "../utils/exportDialogue.js";

export default function ComparisonMatrix({
  matrix,
  evaluations,
  cases,
  models,
  onDeleteEvaluation,
  onRefresh,
}) {
  const [expandedEvalId, setExpandedEvalId] = useState(null);

  const modelNameById = Object.fromEntries(models.map((m) => [m.id, m.name]));
  const caseById = Object.fromEntries(cases.map((c) => [c.id, c]));

  return (
    <div className="matrix-page">
      <div className="matrix-header">
        <div>
          <h2>Сводная матрица сравнения моделей</h2>
          <p className="muted">
            Автоматический расчёт по последним сохранённым оценкам каждого кейса. Проходной порог:
            не менее 38 из 50 баллов, минимум 6/10 по кейсам 1 и 2, 0 критических ошибок.
          </p>
        </div>
        <div className="matrix-actions">
          <button className="btn btn-secondary" onClick={onRefresh}>
            Обновить
          </button>
          <a
            className="btn btn-secondary"
            href={getMatrixExportUrl()}
            download="llm_comparison_matrix.csv"
          >
            Сводная CSV
          </a>
          <a
            className="btn btn-primary"
            href={getMatrixXlsxExportUrl()}
            download="llm_benchmark_full_report.xlsx"
          >
            Полный отчёт Excel (.xlsx)
          </a>
        </div>
      </div>

      {matrix?.recommended_model_name ? (
        <div className="winner-banner">
          <div className="winner-badge">Лидер по результатам тестирования</div>
          <div className="winner-name">{matrix.recommended_model_name}</div>
          <div className="muted">
            Выбрана по сумме баллов качества, отсутствию критических ошибок и скорости ответа.
          </div>
        </div>
      ) : (
        <div className="empty-banner">
          Пока нет сохранённых оценок. Проведите хотя бы один прогон на вкладке «Стенд тестирования»
          и нажмите «Сохранить оценку в матрицу».
        </div>
      )}

      <div className="card table-card">
        <table className="comparison-table">
          <thead>
            <tr>
              <th>Модель</th>
              <th>Параметры</th>
              <th>Кейс 1</th>
              <th>Кейс 2</th>
              <th>Кейс 3</th>
              <th>Кейс 4</th>
              <th>Кейс 5</th>
              <th>Итого / 50</th>
              <th>Ср. ответ, сек</th>
              <th>Диалог, мин</th>
              <th>Рус. язык / 5</th>
              <th>Крит. ошибки</th>
              <th>Статус</th>
              <th>Таблица модели</th>
            </tr>
          </thead>
          <tbody>
            {(matrix?.models || []).map((row) => {
              const isWinner = matrix?.recommended_model_id === row.model_id;
              return (
                <tr key={row.model_id} className={isWinner ? "winner-row" : ""}>
                  <td>
                    <div className="model-cell-name">
                      {row.name}
                      {isWinner && <span className="pill pill-success">Лучшая</span>}
                    </div>
                    <div className="tiny muted">
                      {row.provider === "ollama" ? "Docker + Ollama (GPU)" : "Sber API"}
                    </div>
                  </td>
                  <td>{row.params}</td>
                  {[1, 2, 3, 4, 5].map((cid) => {
                    const val = row.case_scores?.[String(cid)];
                    return (
                      <td key={cid} className="num-cell">
                        {val !== null && val !== undefined ? `${val}/10` : "—"}
                      </td>
                    );
                  })}
                  <td className="num-cell strong-cell">
                    {row.total_score} / 50
                    <div className="tiny muted">({row.completed_cases}/5 кейсов)</div>
                  </td>
                  <td className="num-cell">
                    {row.avg_latency_sec !== null ? `${row.avg_latency_sec}` : "—"}
                  </td>
                  <td className="num-cell">
                    {row.avg_dialogue_minutes !== null ? `${row.avg_dialogue_minutes}` : "—"}
                  </td>
                  <td className="num-cell">
                    {row.avg_russian_quality !== null ? `${row.avg_russian_quality}` : "—"}
                  </td>
                  <td className="num-cell">
                    <span className={row.total_critical_errors > 0 ? "text-danger" : ""}>
                      {row.total_critical_errors}
                    </span>
                  </td>
                  <td>
                    {row.completed_cases < 5 ? (
                      <span className="pill pill-neutral">Не все кейсы</span>
                    ) : row.passes_threshold ? (
                      <span className="pill pill-success">Рекомендована</span>
                    ) : (
                      <span className="pill pill-danger">Ниже порога</span>
                    )}
                  </td>
                  <td>
                    <div className="export-btns">
                      <a
                        className="btn btn-tiny btn-primary"
                        href={getModelXlsxExportUrl(row.model_id)}
                        download
                        title={`Скачать Excel-таблицу оценивания для ${row.name}`}
                      >
                        XLSX
                      </a>
                      <a
                        className="btn btn-tiny btn-secondary"
                        href={getModelCsvExportUrl(row.model_id)}
                        download
                        title={`Скачать CSV-таблицу оценивания для ${row.name}`}
                      >
                        CSV
                      </a>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className="card">
        <h3>История сохранённых прогонов ({evaluations.length})</h3>
        {evaluations.length === 0 ? (
          <p className="muted">История пуста.</p>
        ) : (
          <div className="history-list">
            {evaluations.map((ev) => {
              const isOpen = expandedEvalId === ev.id;
              const modelName = modelNameById[ev.model_id] || ev.model_id;
              const caseObj = caseById[ev.case_id];
              return (
                <div key={ev.id} className="history-item">
                  <div className="history-row">
                    <div>
                      <strong>{modelName}</strong> —{" "}
                      <span>{caseObj?.short_title || `Кейс ${ev.case_id}`}</span>
                      <div className="tiny muted">
                        Балл: <strong>{ev.total_score}/10</strong> · Рус. язык: {ev.russian_quality}/5 ·
                        Ср. ответ: {ev.avg_latency_sec} сек · Диалог: {ev.dialogue_minutes} мин ·
                        Крит. ошибки: {ev.critical_errors}
                        {ev.attached_filenames?.length > 0 &&
                          ` · Файлы: ${ev.attached_filenames.join(", ")}`}
                      </div>
                      {ev.comment && <div className="history-comment">Комментарий: {ev.comment}</div>}
                    </div>
                    <div className="history-controls">
                      <button
                        className="btn btn-small btn-secondary"
                        onClick={() =>
                          downloadDialogueTxt({
                            modelName,
                            modelId: ev.model_id,
                            caseId: ev.case_id,
                            caseTitle: caseObj?.title || "",
                            messages: ev.transcript || [],
                            attachedFilenames: ev.attached_filenames || [],
                          })
                        }
                        disabled={!ev.transcript || ev.transcript.length === 0}
                      >
                        Скачать диалог
                      </button>
                      <button
                        className="btn btn-small btn-secondary"
                        onClick={() => setExpandedEvalId(isOpen ? null : ev.id)}
                      >
                        {isOpen ? "Скрыть диалог" : "Показать диалог"}
                      </button>
                      <button
                        className="btn btn-small btn-danger-outline"
                        onClick={() => onDeleteEvaluation(ev.id)}
                      >
                        Удалить
                      </button>
                    </div>
                  </div>
                  {isOpen && (
                    <div className="history-transcript">
                      {ev.transcript.map((msg, idx) => (
                        <div key={idx} className={`mini-msg mini-${msg.role}`}>
                          <span className="mini-role">
                            {msg.role === "user" ? "Сотрудник (технолог)" : `Модель (${modelName})`}:
                          </span>{" "}
                          <span>{msg.content}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
