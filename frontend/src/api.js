const API_BASE = "/api";

async function handleResponse(resp) {
  if (!resp.ok) {
    let message = `Ошибка HTTP ${resp.status}`;
    try {
      const data = await resp.json();
      if (data?.detail) {
        message = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
      }
    } catch {
      // ignore json parse error
    }
    throw new Error(message);
  }
  return resp.json();
}

export async function fetchModels() {
  const resp = await fetch(`${API_BASE}/models`);
  return handleResponse(resp);
}

export async function pullOllamaModel(modelId) {
  const resp = await fetch(`${API_BASE}/models/pull`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ model_id: modelId }),
  });
  return handleResponse(resp);
}

export async function fetchCases() {
  const resp = await fetch(`${API_BASE}/cases`);
  return handleResponse(resp);
}

export async function loadSampleFiles(caseId) {
  const resp = await fetch(`${API_BASE}/cases/${caseId}/sample-files`, {
    method: "POST",
  });
  return handleResponse(resp);
}

export async function uploadAndParseFiles(fileList) {
  const form = new FormData();
  for (const file of fileList) {
    form.append("files", file);
  }
  const resp = await fetch(`${API_BASE}/files/parse`, {
    method: "POST",
    body: form,
  });
  return handleResponse(resp);
}

export async function sendChatMessage({ modelId, caseId, messages, files, temperature }) {
  const resp = await fetch(`${API_BASE}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      model_id: modelId,
      case_id: caseId,
      messages,
      files,
      temperature,
    }),
  });
  return handleResponse(resp);
}

export async function saveEvaluation(payload) {
  const resp = await fetch(`${API_BASE}/evaluations`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return handleResponse(resp);
}

export async function fetchEvaluations() {
  const resp = await fetch(`${API_BASE}/evaluations`);
  return handleResponse(resp);
}

export async function deleteEvaluation(evalId) {
  const resp = await fetch(`${API_BASE}/evaluations/${evalId}`, {
    method: "DELETE",
  });
  return handleResponse(resp);
}

export async function fetchMatrix() {
  const resp = await fetch(`${API_BASE}/matrix`);
  return handleResponse(resp);
}

export function getMatrixExportUrl() {
  return `${API_BASE}/matrix/export.csv`;
}

export function getMatrixXlsxExportUrl() {
  return `${API_BASE}/matrix/export.xlsx`;
}

export function getModelCsvExportUrl(modelId) {
  return `${API_BASE}/evaluations/export/${encodeURIComponent(modelId)}.csv`;
}

export function getModelXlsxExportUrl(modelId) {
  return `${API_BASE}/evaluations/export/${encodeURIComponent(modelId)}.xlsx`;
}
