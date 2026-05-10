const API_BASE = "http://127.0.0.1:8000";

const form = document.querySelector("#summaryForm");
const previewButton = document.querySelector("#previewButton");
const copyButton = document.querySelector("#copyButton");
const downloadExcelButton = document.querySelector("#downloadExcelButton");
const downloadTextButton = document.querySelector("#downloadTextButton");
const transcriptFile = document.querySelector("#transcriptFile");
const fileName = document.querySelector("#fileName");
const apiStatus = document.querySelector("#apiStatus");
const message = document.querySelector("#message");
const summaryText = document.querySelector("#summaryText");
const keyPoints = document.querySelector("#keyPoints");
const actionItems = document.querySelector("#actionItems");
const emailPreview = document.querySelector("#emailPreview");

let currentTemplateText = "";
let currentTemplateHtml = "";
let currentResult = null;

function payloadFromForm() {
  const data = new FormData(form);
  return {
    transcript: data.get("transcript").trim(),
    subject: data.get("subject").trim() || "Transcript summary",
  };
}

function setLoading(isLoading) {
  previewButton.disabled = isLoading;
  transcriptFile.disabled = isLoading;
}

function setMessage(text, kind = "") {
  message.textContent = text;
  message.className = `message ${kind}`.trim();
}

function renderList(node, values) {
  node.innerHTML = "";
  const items = values && values.length ? values : ["None found"];
  for (const value of items) {
    const li = document.createElement("li");
    li.textContent = value;
    node.append(li);
  }
}

function renderResult(data) {
  currentResult = data;
  summaryText.textContent = data.summary || "No summary returned.";
  renderList(keyPoints, data.key_points);
  renderList(actionItems, data.action_items);
  currentTemplateText = data.email?.body || "";
  currentTemplateHtml = data.email?.html_body || "";

  if (currentTemplateHtml) {
    emailPreview.innerHTML = currentTemplateHtml;
  } else {
    emailPreview.textContent = currentTemplateText;
  }
}

async function requestJson(path, body) {
  const response = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.error || "Request failed.");
  }
  return data;
}

async function uploadTranscript(file) {
  const body = new FormData();
  body.append("file", file);
  const response = await fetch(`${API_BASE}/extract-transcript`, {
    method: "POST",
    body,
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.error || "File upload failed.");
  }
  return data;
}

async function checkApi() {
  try {
    const response = await fetch(`${API_BASE}/health`);
    if (!response.ok) throw new Error("Health check failed");
    apiStatus.textContent = "API online";
    apiStatus.className = "status ok";
  } catch {
    apiStatus.textContent = "API offline";
    apiStatus.className = "status warn";
  }
}

function downloadBlob(filename, content, type) {
  const blob = new Blob([content], { type });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

function escapeHtml(value = "") {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function excelDocument(data) {
  const meeting = data.meeting || {};
  const rows = data.mom_items || [];
  const detailRows = [
    ["Template Subject", data.email?.subject || "Transcript summary"],
    ["Meeting Topic", meeting.title || "Not specified"],
    ["Date & Time", meeting.date_time || "Not specified"],
    ["Total Expected", meeting.total_expected || "Not specified"],
    ["Total Present", meeting.total_present || "Not specified"],
    ["Absent", meeting.absent || "Not specified"],
    ["Recorded by", meeting.recorded_by || "Not specified"],
    ["Overall Summary", data.summary || ""],
  ];
  const detailHtml = detailRows
    .map(
      ([label, value]) =>
        `<tr><th>${escapeHtml(label)}</th><td>${escapeHtml(value)}</td></tr>`,
    )
    .join("");
  const momHtml = rows
    .map(
      (item, index) => `<tr>
        <td>${index + 1}</td>
        <td>${escapeHtml(item.topic_discussed)}</td>
        <td>${escapeHtml(item.key_points_decisions)}</td>
        <td>${escapeHtml(item.action_item)}</td>
        <td>${escapeHtml(item.owner)}</td>
        <td>${escapeHtml(item.eta)}</td>
        <td>${escapeHtml(item.recorded_on)}</td>
        <td>${escapeHtml(item.status)}</td>
      </tr>`,
    )
    .join("");

  return `<!doctype html>
<html>
  <head>
    <meta charset="utf-8" />
    <style>
      table { border-collapse: collapse; font-family: Arial, sans-serif; }
      th, td { border: 1px solid #334155; padding: 8px; vertical-align: top; }
      th { background: #24a7d8; color: #111827; }
    </style>
  </head>
  <body>
    <table>${detailHtml}</table>
    <br />
    <table>
      <thead>
        <tr>
          <th>#</th>
          <th>Topic Discussed</th>
          <th>Key Points &amp; Decisions</th>
          <th>Action Item</th>
          <th>Owner</th>
          <th>ETA</th>
          <th>Recorded on</th>
          <th>Status</th>
        </tr>
      </thead>
      <tbody>${momHtml}</tbody>
    </table>
  </body>
</html>`;
}

transcriptFile.addEventListener("change", async () => {
  const file = transcriptFile.files?.[0];
  if (!file) return;

  fileName.textContent = file.name;
  setLoading(true);
  setMessage("Reading transcript file...");
  try {
    const data = await uploadTranscript(file);
    form.elements.transcript.value = data.transcript;
    setMessage("Transcript loaded from file.", "success");
  } catch (error) {
    setMessage(error.message, "error");
  } finally {
    setLoading(false);
  }
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  setLoading(true);
  setMessage("Generating template...");
  try {
    const data = await requestJson("/generate-template", payloadFromForm());
    renderResult(data);
    setMessage("Template ready.", "success");
  } catch (error) {
    setMessage(error.message, "error");
  } finally {
    setLoading(false);
  }
});

copyButton.addEventListener("click", async () => {
  const text = currentTemplateText || emailPreview.textContent || summaryText.textContent;
  await navigator.clipboard.writeText(text);
  setMessage("Copied template.", "success");
});

downloadExcelButton.addEventListener("click", () => {
  if (!currentResult) {
    setMessage("Generate a template before downloading Excel.", "error");
    return;
  }
  downloadBlob(
    "transcript-template.xls",
    excelDocument(currentResult),
    "application/vnd.ms-excel;charset=utf-8",
  );
  setMessage("Excel file downloaded.", "success");
});

downloadTextButton.addEventListener("click", () => {
  const text = currentTemplateText || emailPreview.textContent;
  if (!text) {
    setMessage("Generate a template before downloading text.", "error");
    return;
  }
  downloadBlob("transcript-template.txt", text, "text/plain;charset=utf-8");
  setMessage("Text file downloaded.", "success");
});

checkApi();
