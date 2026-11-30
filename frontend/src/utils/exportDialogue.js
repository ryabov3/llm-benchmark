function sanitizeModelName(name) {
  return (name || "Model")
    .replace(/[\\/:*?"<>|()]+/g, "")
    .trim()
    .replace(/\s+/g, "_");
}

export function downloadDialogueTxt({
  modelName,
  modelId,
  caseId,
  caseTitle,
  messages,
  attachedFilenames = [],
}) {
  if (!messages || messages.length === 0) return;

  const safeModel = sanitizeModelName(modelName || modelId);
  const filename = `${safeModel}_кейс_${caseId}.txt`;

  const headerLines = [
    `Модель: ${modelName || modelId}${modelId && modelName !== modelId ? ` (${modelId})` : ""}`,
    `Кейс: Кейс ${caseId}${caseTitle ? ` — ${caseTitle}` : ""}`,
    `Дата выгрузки: ${new Date().toLocaleString("ru-RU")}`,
    `Загруженные файлы: ${attachedFilenames.length > 0 ? attachedFilenames.join(", ") : "нет"}`,
    "============================================================",
    "",
  ];

  const bodyBlocks = messages.map((msg, idx) => {
    const isUser = msg.role === "user";
    const speaker = isUser
      ? "СОТРУДНИК (ТЕХНОЛОГ)"
      : `МОДЕЛЬ (${modelName || modelId})`;
    const timing =
      !isUser && msg.latency_sec !== undefined && msg.latency_sec !== null
        ? ` [время ответа: ${msg.latency_sec} сек]`
        : "";

    return `[${idx + 1}] ${speaker}${timing}:\n${msg.content.trim()}\n`;
  });

  const fullText =
    "\uFEFF" + headerLines.join("\n") + bodyBlocks.join("\n------------------------------------------------------------\n\n");

  const blob = new Blob([fullText], { type: "text/plain;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}
