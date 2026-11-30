import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  deleteEvaluation,
  fetchCases,
  fetchEvaluations,
  fetchMatrix,
  fetchModels,
  getModelCsvExportUrl,
  getModelXlsxExportUrl,
  loadSampleFiles,
  pullOllamaModel,
  saveEvaluation,
  sendChatMessage,
  uploadAndParseFiles,
} from "./api.js";
import ComparisonMatrix from "./components/ComparisonMatrix.jsx";
import MarkdownText from "./components/MarkdownText.jsx";
import { downloadDialogueTxt } from "./utils/exportDialogue.js";

export default function App() {
  const [activeTab, setActiveTab] = useState("workbench");

  const [models, setModels] = useState([]);
  const [ollamaOnline, setOllamaOnline] = useState(false);
  const [cases, setCases] = useState([]);
  const [matrix, setMatrix] = useState(null);
  const [evaluations, setEvaluations] = useState([]);

  const [selectedModelId, setSelectedModelId] = useState("qwen3.5:4b");
  const [selectedCaseId, setSelectedCaseId] = useState(1);
  const [temperature, setTemperature] = useState(0.3);

  const [attachedFiles, setAttachedFiles] = useState([]);
  const [messages, setMessages] = useState([]);
  const [inputText, setInputText] = useState("");
  const [dialogueStartedAt, setDialogueStartedAt] = useState(null);

  const [isSending, setIsSending] = useState(false);
  const [isParsingFiles, setIsParsingFiles] = useState(false);
  const [pullingModelId, setPullingModelId] = useState(null);
  const [errorBanner, setErrorBanner] = useState("");
  const [statusToast, setStatusToast] = useState("");
  const [showReference, setShowReference] = useState(true);

  const [checklistScores, setChecklistScores] = useState([2, 2, 2, 2, 2]);
  const [russianQuality, setRussianQuality] = useState(4);
  const [criticalErrors, setCriticalErrors] = useState(0);
  const [comment, setComment] = useState("");
  const [isSavingEval, setIsSavingEval] = useState(false);

  const chatEndRef = useRef(null);
  const fileInputRef = useRef(null);

  const currentModel = useMemo(
    () => models.find((m) => m.id === selectedModelId) || null,
    [models, selectedModelId]
  );

  const currentCase = useMemo(
    () => cases.find((c) => c.id === selectedCaseId) || null,
    [cases, selectedCaseId]
  );

  const attachedFilenameSet = useMemo(
    () => new Set(attachedFiles.map((f) => f.filename)),
    [attachedFiles]
  );

  const assistantLatencies = useMemo(
    () => messages.filter((m) => m.role === "assistant" && typeof m.latency_sec === "number"),
    [messages]
  );

  const avgLatencySec = useMemo(() => {
    if (assistantLatencies.length === 0) return 0;
    const sum = assistantLatencies.reduce((acc, m) => acc + m.latency_sec, 0);
    return Number((sum / assistantLatencies.length).toFixed(2));
  }, [assistantLatencies]);

  const dialogueMinutes = useMemo(() => {
    if (!dialogueStartedAt) return 0;
    const diffMs = Date.now() - dialogueStartedAt;
    return Number(Math.max(0.1, diffMs / 60000).toFixed(1));
  }, [dialogueStartedAt, messages.length]);

  const totalChecklistScore = useMemo(
    () => checklistScores.reduce((acc, v) => acc + v, 0),
    [checklistScores]
  );

  async function refreshAll() {
    try {
      const [modelsData, casesData, matrixData, evalsData] = await Promise.all([
        fetchModels(),
        fetchCases(),
        fetchMatrix(),
        fetchEvaluations(),
      ]);
      setModels(modelsData.models || []);
      setOllamaOnline(Boolean(modelsData.ollama_online));
      if (typeof modelsData.default_temperature === "number") {
        setTemperature(modelsData.default_temperature);
      }
      setCases(casesData || []);
      setMatrix(matrixData);
      setEvaluations(evalsData || []);
    } catch (err) {
      setErrorBanner(`Не удалось загрузить данные с сервера: ${err.message}`);
    }
  }

  useEffect(() => {
    refreshAll();
  }, []);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isSending]);

  function resetDialogue(clearFiles = false) {
    setMessages([]);
    setInputText("");
    setDialogueStartedAt(null);
    setErrorBanner("");
    setChecklistScores([2, 2, 2, 2, 2]);
    setRussianQuality(4);
    setCriticalErrors(0);
    setComment("");
    if (clearFiles) {
      setAttachedFiles([]);
    }
  }

  function handleSelectCase(caseId) {
    setSelectedCaseId(caseId);
    resetDialogue(true);
  }

  function handleSelectModel(modelId) {
    setSelectedModelId(modelId);
    resetDialogue(false);
  }

  async function handlePullModel(modelId, e) {
    e.stopPropagation();
    setPullingModelId(modelId);
    setErrorBanner("");
    try {
      await pullOllamaModel(modelId);
      setStatusToast(`Модель ${modelId} успешно загружена в Ollama.`);
      const modelsData = await fetchModels();
      setModels(modelsData.models || []);
      setOllamaOnline(Boolean(modelsData.ollama_online));
    } catch (err) {
      setErrorBanner(err.message);
    } finally {
      setPullingModelId(null);
    }
  }

  async function handleLoadSampleFiles() {
    if (!currentCase) return;
    setIsParsingFiles(true);
    setErrorBanner("");
    try {
      const parsed = await loadSampleFiles(currentCase.id);
      setAttachedFiles(parsed);
      setStatusToast(`Загружены штатные файлы для кейса №${currentCase.id} (${parsed.length} шт.).`);
    } catch (err) {
      setErrorBanner(err.message);
    } finally {
      setIsParsingFiles(false);
    }
  }

  async function handleManualUpload(e) {
    const files = e.target.files;
    if (!files || files.length === 0) return;
    setIsParsingFiles(true);
    setErrorBanner("");
    try {
      const parsed = await uploadAndParseFiles(files);
      setAttachedFiles((prev) => [...prev, ...parsed]);
      setStatusToast(`Разобрано файлов: ${parsed.length}.`);
    } catch (err) {
      setErrorBanner(err.message);
    } finally {
      setIsParsingFiles(false);
      e.target.value = "";
    }
  }

  function handleRemoveFile(index) {
    setAttachedFiles((prev) => prev.filter((_, idx) => idx !== index));
  }

  async function handleSendText(textToSend) {
    const trimmed = (textToSend ?? inputText).trim();
    if (!trimmed || isSending || !currentCase) return;

    setErrorBanner("");
    setStatusToast("");
    if (!dialogueStartedAt) {
      setDialogueStartedAt(Date.now());
    }

    const nextMessages = [...messages, { role: "user", content: trimmed }];
    setMessages(nextMessages);
    setInputText("");
    setIsSending(true);

    try {
      const res = await sendChatMessage({
        modelId: selectedModelId,
        caseId: currentCase.id,
        messages: nextMessages,
        files: attachedFiles,
        temperature,
      });

      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: res.reply,
          latency_sec: res.latency_sec,
          prompt_tokens: res.prompt_tokens,
          completion_tokens: res.completion_tokens,
        },
      ]);
    } catch (err) {
      setErrorBanner(err.message);
    } finally {
      setIsSending(false);
    }
  }

  function handleDownloadCurrentDialogue() {
    if (!currentCase || messages.length === 0) return;
    downloadDialogueTxt({
      modelName: currentModel?.name || selectedModelId,
      modelId: selectedModelId,
      caseId: currentCase.id,
      caseTitle: currentCase.title,
      messages,
      attachedFilenames: attachedFiles.map((f) => f.filename),
    });
  }

  async function handleSaveEvaluation() {
    if (!currentCase || messages.length === 0) {
      setErrorBanner("Сначала проведите диалог с моделью, затем сохраните оценку.");
      return;
    }
    setIsSavingEval(true);
    setErrorBanner("");
    try {
      await saveEvaluation({
        model_id: selectedModelId,
        case_id: currentCase.id,
        checklist_scores: checklistScores,
        russian_quality: russianQuality,
        critical_errors: criticalErrors,
        avg_latency_sec: avgLatencySec,
        dialogue_minutes: dialogueMinutes,
        comment,
        transcript: messages.map((m) => ({
          role: m.role,
          content: m.content,
          latency_sec: m.latency_sec ?? null,
        })),
        attached_filenames: attachedFiles.map((f) => f.filename),
      });
      const [matrixData, evalsData] = await Promise.all([fetchMatrix(), fetchEvaluations()]);
      setMatrix(matrixData);
      setEvaluations(evalsData);
      setStatusToast(
        `Оценка сохранена (${currentModel?.name}, Кейс ${currentCase.id}: ${totalChecklistScore}/10).`
      );
    } catch (err) {
      setErrorBanner(err.message);
    } finally {
      setIsSavingEval(false);
    }
  }

  async function handleDeleteEvaluation(evalId) {
    try {
      await deleteEvaluation(evalId);
      const [matrixData, evalsData] = await Promise.all([fetchMatrix(), fetchEvaluations()]);
      setMatrix(matrixData);
      setEvaluations(evalsData);
    } catch (err) {
      setErrorBanner(err.message);
    }
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-title">Стенд выбора ИИ-модели для подготовки ТЗ</div>
          <div className="brand-sub">Docker + Ollama GPU (6 моделей ≤ 6B) vs GigaChat Lite API</div>
        </div>

        <nav className="nav-tabs">
          <button
            className={`nav-tab ${activeTab === "workbench" ? "active" : ""}`}
            onClick={() => setActiveTab("workbench")}
          >
            Стенд тестирования
          </button>
          <button
            className={`nav-tab ${activeTab === "matrix" ? "active" : ""}`}
            onClick={() => setActiveTab("matrix")}
          >
            Сводная матрица ({evaluations.length})
          </button>
        </nav>

        <div className="status-group">
          <span className={`pill ${ollamaOnline ? "pill-success" : "pill-danger"}`}>
            Ollama GPU: {ollamaOnline ? "онлайн" : "офлайн"}
          </span>
          <button className="btn btn-small btn-secondary" onClick={refreshAll}>
            Обновить статус
          </button>
        </div>
      </header>

      {errorBanner && (
        <div className="alert alert-error">
          <span>{errorBanner}</span>
          <button className="alert-close" onClick={() => setErrorBanner("")}>
            ×
          </button>
        </div>
      )}

      {statusToast && (
        <div className="alert alert-success">
          <span>{statusToast}</span>
          <button className="alert-close" onClick={() => setStatusToast("")}>
            ×
          </button>
        </div>
      )}

      {activeTab === "matrix" ? (
        <main className="main-single">
          <ComparisonMatrix
            matrix={matrix}
            evaluations={evaluations}
            cases={cases}
            models={models}
            onDeleteEvaluation={handleDeleteEvaluation}
            onRefresh={refreshAll}
          />
        </main>
      ) : (
        <main className="workbench-grid">
          {/* ЛЕВАЯ КОЛОНКА: Выбор модели и кейса */}
          <aside className="sidebar-col">
            <section className="card">
              <h3>1. Выбор модели ({models.length})</h3>
              <div className="selector-list">
                {models.map((m) => {
                  const selected = m.id === selectedModelId;
                  return (
                    <div
                      key={m.id}
                      className={`selector-card ${selected ? "selected" : ""}`}
                      onClick={() => handleSelectModel(m.id)}
                    >
                      <div className="selector-top">
                        <strong>{m.name}</strong>
                        <span className="tag">{m.params}</span>
                      </div>
                      <div className="tiny muted">{m.description}</div>
                      <div className="selector-footer">
                        <span
                          className={`pill ${
                            m.status === "ready"
                              ? "pill-success"
                              : m.status === "not_pulled"
                              ? "pill-warning"
                              : "pill-danger"
                          }`}
                        >
                          {m.status === "ready"
                            ? "Готова"
                            : m.status === "not_pulled"
                            ? "Не скачана"
                            : m.status === "ollama_offline"
                            ? "Ollama офлайн"
                            : "Нет ключа API"}
                        </span>
                        {m.provider === "ollama" && m.status === "not_pulled" && (
                          <button
                            className="btn btn-tiny btn-primary"
                            disabled={pullingModelId === m.id}
                            onClick={(e) => handlePullModel(m.id, e)}
                          >
                            {pullingModelId === m.id ? "Скачивание..." : "Скачать"}
                          </button>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>

              <div className="temp-control">
                <label>
                  Температура генерации: <strong>{temperature}</strong>
                </label>
                <input
                  type="range"
                  min="0"
                  max="1"
                  step="0.1"
                  value={temperature}
                  onChange={(e) => setTemperature(Number(e.target.value))}
                />
                <div className="tiny muted">Рекомендуется 0.2–0.4 для честного сравнения</div>
              </div>
            </section>

            <section className="card">
              <h3>2. Выбор тест-кейса</h3>
              <div className="selector-list">
                {cases.map((c) => {
                  const selected = c.id === selectedCaseId;
                  return (
                    <div
                      key={c.id}
                      className={`selector-card ${selected ? "selected" : ""}`}
                      onClick={() => handleSelectCase(c.id)}
                    >
                      <div className="selector-top">
                        <strong>{c.short_title}</strong>
                        <span className={`pill ${c.requires_files ? "pill-info" : "pill-neutral"}`}>
                          {c.requires_files ? "С файлами" : "Диалог"}
                        </span>
                      </div>
                      <div className="tiny muted">{c.focus}</div>
                      {c.requires_files && c.sample_files?.length > 0 && (
                        <div className="sidebar-files-hint">
                          Файлы:{" "}
                          {c.sample_files.map((sf) => sf.filename).join(" + ")}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </section>
          </aside>

          {/* ЦЕНТРАЛЬНАЯ КОЛОНКА: Файлы, эталон, чат */}
          <section className="chat-col">
            {currentCase && (
              <div className="card case-header-card">
                <div className="case-title-row">
                  <div>
                    <h2>
                      Кейс {currentCase.id}. {currentCase.title}
                    </h2>
                    <div className="tiny muted">Объект: {currentCase.object}</div>
                  </div>
                  <button
                    className="btn btn-small btn-secondary"
                    onClick={() => setShowReference((v) => !v)}
                  >
                    {showReference ? "Скрыть эталон" : "Показать эталон"}
                  </button>
                </div>

                {/* Блок загрузки файлов с явным перечнем требуемых файлов */}
                <div className="files-bar">
                  {currentCase.requires_files && currentCase.sample_files?.length > 0 && (
                    <div className="required-files-box">
                      <div className="required-files-title">
                        Какие файлы нужно загрузить для Кейса №{currentCase.id}:
                      </div>
                      <div className="required-files-list">
                        {currentCase.sample_files.map((sf, idx) => {
                          const isLoaded = attachedFilenameSet.has(sf.filename);
                          return (
                            <div key={idx} className="required-file-row">
                              <div>
                                <span className="mono required-filename">{sf.filename}</span>
                                <div className="tiny muted">{sf.description}</div>
                              </div>
                              <span
                                className={`pill ${isLoaded ? "pill-success" : "pill-warning"}`}
                              >
                                {isLoaded ? "Загружен" : "Нужно загрузить"}
                              </span>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  )}

                  <div className="files-bar-actions">
                    {currentCase.requires_files && (
                      <button
                        className="btn btn-small btn-primary"
                        onClick={handleLoadSampleFiles}
                        disabled={isParsingFiles}
                      >
                        {isParsingFiles
                          ? "Чтение файлов..."
                          : `Загрузить штатные файлы кейса (${currentCase.sample_files.length})`}
                      </button>
                    )}
                    <button
                      className="btn btn-small btn-secondary"
                      onClick={() => fileInputRef.current?.click()}
                      disabled={isParsingFiles}
                    >
                      + Прикрепить файл вручную (PDF/DOCX/TXT)
                    </button>
                    <input
                      ref={fileInputRef}
                      type="file"
                      multiple
                      accept=".pdf,.docx,.txt"
                      style={{ display: "none" }}
                      onChange={handleManualUpload}
                    />
                  </div>

                  {attachedFiles.length > 0 && (
                    <div className="file-chips">
                      {attachedFiles.map((f, idx) => (
                        <div key={`${f.filename}-${idx}`} className="file-chip">
                          <span className="mono">{f.filename}</span>
                          <span className="tiny muted">({f.chars} симв.)</span>
                          <button
                            className="chip-remove"
                            onClick={() => handleRemoveFile(idx)}
                            title="Убрать файл"
                          >
                            ×
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {showReference && (
                  <div className="reference-grid">
                    <div>
                      <div className="ref-title">Эталонные ожидания</div>
                      <ul className="ref-list">
                        {currentCase.expected.map((item, idx) => (
                          <li key={idx}>{item}</li>
                        ))}
                      </ul>
                    </div>
                    <div>
                      <div className="ref-title ref-danger">Анти-паттерны (критерии провала)</div>
                      <ul className="ref-list">
                        {currentCase.anti_patterns.map((item, idx) => (
                          <li key={idx}>{item}</li>
                        ))}
                      </ul>
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* Лента диалога */}
            <div className="card chat-card">
              <div className="chat-toolbar">
                <div>
                  Активная модель: <strong>{currentModel?.name || selectedModelId}</strong>
                  {avgLatencySec > 0 && (
                    <span className="tiny muted">
                      {" "}
                      · Ср. ответ: {avgLatencySec} сек · Диалог: {dialogueMinutes} мин
                    </span>
                  )}
                </div>
                <div className="export-btns">
                  <button
                    className="btn btn-small btn-secondary"
                    onClick={handleDownloadCurrentDialogue}
                    disabled={messages.length === 0}
                    title="Скачать диалог с разделением участников (НазваниеМодели_кейс_номеркейса.txt)"
                  >
                    Скачать диалог (.txt)
                  </button>
                  <button
                    className="btn btn-small btn-secondary"
                    onClick={() => resetDialogue(false)}
                    disabled={messages.length === 0 || isSending}
                  >
                    Сбросить диалог
                  </button>
                </div>
              </div>

              <div className="chat-messages">
                {messages.length === 0 ? (
                  <div className="chat-empty">
                    <p>Диалог ещё не начат.</p>
                    {currentCase && (
                      <button
                        className="btn btn-primary"
                        disabled={isSending}
                        onClick={() => handleSendText(currentCase.starter_prompt)}
                      >
                        Отправить стартовый промпт кейса №{currentCase.id}
                      </button>
                    )}
                  </div>
                ) : (
                  messages.map((msg, idx) => (
                    <div key={idx} className={`msg-bubble msg-${msg.role}`}>
                      <div className="msg-meta">
                        <strong>
                          {msg.role === "user"
                            ? "Сотрудник (технолог)"
                            : currentModel?.name || "Модель"}
                        </strong>
                        {msg.latency_sec !== undefined && msg.latency_sec !== null && (
                          <span className="tiny muted">
                            {msg.latency_sec} сек
                            {msg.completion_tokens ? ` · ${msg.completion_tokens} токенов` : ""}
                          </span>
                        )}
                      </div>
                      {msg.role === "assistant" ? (
                        <MarkdownText content={msg.content} />
                      ) : (
                        <div className="user-text">{msg.content}</div>
                      )}
                    </div>
                  ))
                )}

                {isSending && (
                  <div className="msg-bubble msg-assistant loading-bubble">
                    Модель {currentModel?.name} формирует ответ...
                  </div>
                )}
                <div ref={chatEndRef} />
              </div>

              {/* Быстрые реплики по сценарию кейса */}
              {currentCase && (
                <div className="scripted-replies">
                  <div className="tiny muted">
                    Быстрые реплики из сценария диалога (для одинакового прогона всех моделей):
                  </div>
                  <div className="reply-buttons">
                    {messages.length === 0 && (
                      <button
                        className="btn btn-tiny btn-secondary"
                        disabled={isSending}
                        onClick={() => handleSendText(currentCase.starter_prompt)}
                      >
                        Стартовый промпт
                      </button>
                    )}
                    {currentCase.dialogue_replies.map((rep, idx) => (
                      <button
                        key={idx}
                        className="btn btn-tiny btn-secondary"
                        disabled={isSending}
                        onClick={() => handleSendText(rep.text)}
                        title={rep.text}
                      >
                        {rep.label}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {/* Поле ввода */}
              <div className="chat-input-row">
                <textarea
                  rows={3}
                  placeholder="Введите сообщение технолога или выберите готовую реплику из сценария выше..."
                  value={inputText}
                  onChange={(e) => setInputText(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !e.shiftKey) {
                      e.preventDefault();
                      handleSendText();
                    }
                  }}
                />
                <button
                  className="btn btn-primary send-btn"
                  disabled={isSending || !inputText.trim()}
                  onClick={() => handleSendText()}
                >
                  {isSending ? "Ждём..." : "Отправить"}
                </button>
              </div>
            </div>
          </section>

          {/* ПРАВАЯ КОЛОНКА: Чек-лист оценки */}
          <aside className="eval-col">
            <section className="card">
              <div className="eval-header">
                <h3>3. Оценка результата</h3>
                <span className="score-badge">{totalChecklistScore} / 10</span>
              </div>
              <p className="tiny muted">
                Шкала: 0 — не выполнено/ошибка, 1 — частично, 2 — полностью и точно.
              </p>

              {currentCase && (
                <div className="checklist-list">
                  {currentCase.checklist.map((item, idx) => (
                    <div key={idx} className="checklist-item">
                      <div className="checklist-label">
                        {idx + 1}. {item}
                      </div>
                      <div className="score-toggle">
                        {[0, 1, 2].map((val) => (
                          <button
                            key={val}
                            className={`score-btn ${checklistScores[idx] === val ? "active" : ""}`}
                            onClick={() =>
                              setChecklistScores((prev) =>
                                prev.map((cur, i) => (i === idx ? val : cur))
                              )
                            }
                          >
                            {val}
                          </button>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              )}

              <div className="eval-metrics">
                <div className="field-row">
                  <label>Русский тех. язык (1–5)</label>
                  <input
                    type="number"
                    min={1}
                    max={5}
                    value={russianQuality}
                    onChange={(e) =>
                      setRussianQuality(Math.min(5, Math.max(1, Number(e.target.value) || 1)))
                    }
                  />
                </div>
                <div className="field-row">
                  <label>Критические ошибки (шт)</label>
                  <input
                    type="number"
                    min={0}
                    max={20}
                    value={criticalErrors}
                    onChange={(e) => setCriticalErrors(Math.max(0, Number(e.target.value) || 0))}
                  />
                </div>
                <div className="field-row">
                  <label>Ср. время ответа</label>
                  <strong>{avgLatencySec} сек</strong>
                </div>
                <div className="field-row">
                  <label>Время диалога (≤ 40 мин)</label>
                  <strong>{dialogueMinutes} мин</strong>
                </div>
              </div>

              <div className="comment-box">
                <label>Комментарий по прогону</label>
                <textarea
                  rows={3}
                  placeholder="Замечания: галлюцинации, упоминание брендов, стиль вопросов..."
                  value={comment}
                  onChange={(e) => setComment(e.target.value)}
                />
              </div>

              <button
                className="btn btn-primary full-width"
                disabled={isSavingEval || messages.length === 0}
                onClick={handleSaveEvaluation}
              >
                {isSavingEval ? "Сохранение..." : "Сохранить оценку в матрицу"}
              </button>

              {currentModel && (
                <div className="model-export-box">
                  <div className="tiny muted">Скачать таблицу оценок для {currentModel.name}:</div>
                  <div className="export-btns">
                    <a
                      className="btn btn-small btn-secondary full-width"
                      href={getModelXlsxExportUrl(currentModel.id)}
                      download
                    >
                      Excel (.xlsx)
                    </a>
                    <a
                      className="btn btn-small btn-secondary full-width"
                      href={getModelCsvExportUrl(currentModel.id)}
                      download
                    >
                      CSV
                    </a>
                  </div>
                </div>
              )}
            </section>
          </aside>
        </main>
      )}
    </div>
  );
}
