const API_BASE = "http://127.0.0.1:8000";

const form = document.querySelector("#summaryForm");
const previewButton = document.querySelector("#previewButton");
const copyButton = document.querySelector("#copyButton");
const downloadExcelButton = document.querySelector("#downloadExcelButton");
const downloadPptxButton = document.querySelector("#downloadPptxButton");
const downloadTextButton = document.querySelector("#downloadTextButton");
const transcriptFile = document.querySelector("#transcriptFile");
const fileName = document.querySelector("#fileName");
const apiStatus = document.querySelector("#apiStatus");
const message = document.querySelector("#message");
const summaryText = document.querySelector("#summaryText");
const keyPoints = document.querySelector("#keyPoints");
const actionItems = document.querySelector("#actionItems");
const emailPreview = document.querySelector("#emailPreview");
const outlookAppButton = document.querySelector("#outlookAppButton");
const outlookWebButton = document.querySelector("#outlookWebButton");
const outlookDraftButton = document.querySelector("#outlookDraftButton");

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

function utf8ToBase64(text) {
  const bytes = new TextEncoder().encode(text);
  let binary = "";
  const chunk = 8192;
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode.apply(null, bytes.subarray(i, Math.min(i + chunk, bytes.length)));
  }
  return btoa(binary);
}

function foldBase64(b64) {
  const lines = [];
  for (let i = 0; i < b64.length; i += 76) {
    lines.push(b64.slice(i, i + 76));
  }
  return lines.join("\r\n");
}

function rfc2047Subject(subject) {
  const s = String(subject || "Transcript summary")
    .replace(/\r|\n/g, " ")
    .trim();
  if (!/^[\x20-\x7E]*$/.test(s)) {
    const b64 = btoa(unescape(encodeURIComponent(s)));
    return `=?UTF-8?B?${b64}?=`;
  }
  return s;
}

/** Inner HTML from API full document so the email body is not nested HTML documents. */
function extractEmailBodyInnerHtml(fullHtml) {
  if (!fullHtml?.trim()) return "";
  try {
    const doc = new DOMParser().parseFromString(fullHtml, "text/html");
    const inner = doc.body?.innerHTML?.trim();
    return inner || "";
  } catch {
    return "";
  }
}

function htmlDocumentForOutlookDraft() {
  const inner = extractEmailBodyInnerHtml(currentTemplateHtml);
  if (inner) {
    return `<!DOCTYPE html>\r\n<html>\r\n<head><meta charset="utf-8"></head>\r\n<body>${inner}</body>\r\n</html>`;
  }
  const plain = currentTemplateText || emailPreview.textContent?.trim() || "";
  return `<!DOCTYPE html>\r\n<html>\r\n<head><meta charset="utf-8"></head>\r\n<body><pre>${escapeHtml(plain)}</pre></body>\r\n</html>`;
}

/**
 * RFC 5322-style multipart MIME message Outlook can open as a draft (HTML body preserved).
 */
function buildOutlookDraftEml(subject, plainText, htmlDocument) {
  const boundary = `b_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 11)}`;
  const crlf = "\r\n";
  const plain = plainText ?? "";
  const html = htmlDocument ?? "";
  const plainB64 = foldBase64(utf8ToBase64(plain));
  const htmlB64 = foldBase64(utf8ToBase64(html));

  const headers = [
    `From: "Transcript Mailer" <noreply@local.invalid>`,
    `Subject: ${rfc2047Subject(subject)}`,
    "MIME-Version: 1.0",
    `Date: ${new Date().toUTCString()}`,
    `Content-Type: multipart/alternative; boundary="${boundary}"`,
    "X-Unsent: 1",
    "",
  ].join(crlf);

  const textPart = [
    `--${boundary}`,
    "Content-Type: text/plain; charset=UTF-8",
    "Content-Transfer-Encoding: base64",
    "",
    plainB64,
    "",
  ].join(crlf);

  const htmlPart = [
    `--${boundary}`,
    "Content-Type: text/html; charset=UTF-8",
    "Content-Transfer-Encoding: base64",
    "",
    htmlB64,
    "",
  ].join(crlf);

  return `${headers}${textPart}${htmlPart}--${boundary}--${crlf}`;
}

const COMPOSE_BODY_NOTE =
  "\n\n[Truncated — use “Draft (.eml)” for the full body with HTML tables.]";

function truncateComposePlainBody(plain, maxChars) {
  const text = plain ?? "";
  if (text.length <= maxChars) return text;
  const budget = Math.max(120, maxChars - COMPOSE_BODY_NOTE.length);
  return text.slice(0, budget) + COMPOSE_BODY_NOTE;
}

/** Outlook / mailto URLs decode best with CRLF. */
function normalizeComposePlainBody(plain) {
  return String(plain ?? "")
    .replace(/\r\n/g, "\n")
    .replace(/\r/g, "\n")
    .replace(/\n/g, "\r\n");
}

function isLikelyWindows() {
  const ua = navigator.userAgent || "";
  if (/Windows/i.test(ua)) return true;
  if (navigator.userAgentData?.platform === "Windows") return true;
  return false;
}

/**
 * Opens desktop Outlook on Windows (ms-outlook://) or the default mail client (mailto:).
 * Body is plain text only (same as API email.body).
 */
function openOutlookOrMailAppCompose(subject, plainBody) {
  const normalized = normalizeComposePlainBody(plainBody);
  const capped = truncateComposePlainBody(normalized, 2000);
  const q = `subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(capped)}`;
  if (isLikelyWindows()) {
    window.location.href = `ms-outlook://compose?${q}`;
  } else {
    window.location.href = `mailto:?${q}`;
  }
}

function openOutlookWebCompose(subject, plainBody) {
  const base = "https://outlook.office.com/mail/deeplink/compose";
  const normalized = normalizeComposePlainBody(plainBody);
  let maxBody = 3200;
  let url = "";
  for (let i = 0; i < 8; i++) {
    const capped = truncateComposePlainBody(normalized, maxBody);
    // encodeURIComponent (not URLSearchParams) so spaces are %20, not "+", in OWA.
    url = `${base}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(capped)}`;
    if (url.length <= 7600) break;
    maxBody -= 450;
  }
  window.open(url, "_blank", "noopener,noreferrer");
}

function composeSubjectAndPlain() {
  if (!currentResult) return null;
  const subject =
    currentResult.email?.subject?.trim() || payloadFromForm().subject || "Transcript summary";
  const plain =
    currentResult.email?.body ||
    currentTemplateText ||
    emailPreview.textContent?.trim() ||
    "";
  return { subject, plain };
}

/**
 * Excel opens HTML; use the same document as the on-screen preview so layout matches.
 */
function excelDocument(data) {
  const htmlBody = data.email?.html_body?.trim();
  if (htmlBody) {
    return htmlBody;
  }
  const plain =
    data.email?.body ||
    data.summary ||
    emailPreview.textContent?.trim() ||
    "";
  return `<!doctype html>
<html>
  <head>
    <meta charset="utf-8" />
    <style>
      body {
        margin: 16px;
        font-family: Arial, sans-serif;
      }
      pre {
        white-space: pre-wrap;
        margin: 0;
      }
    </style>
  </head>
  <body><pre>${escapeHtml(plain)}</pre></body>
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

downloadPptxButton.addEventListener("click", async () => {
  if (!currentResult) {
    setMessage("Generate a template before exporting PowerPoint.", "error");
    return;
  }
  setLoading(true);
  setMessage("Building PowerPoint…");
  try {
    const response = await fetch(`${API_BASE}/export-pptx`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(currentResult),
    });
    const ct = response.headers.get("Content-Type") || "";
    if (!response.ok) {
      let detail = "Export failed.";
      if (ct.includes("application/json")) {
        try {
          const err = await response.json();
          if (err.error) detail = err.error;
        } catch {
          /* ignore */
        }
      }
      throw new Error(detail);
    }
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "transcript-mom.pptx";
    document.body.append(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
    setMessage("PowerPoint file downloaded.", "success");
  } catch (error) {
    setMessage(error.message, "error");
  } finally {
    setLoading(false);
  }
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

outlookAppButton.addEventListener("click", () => {
  const data = composeSubjectAndPlain();
  if (!data) {
    setMessage("Generate a template before opening Outlook.", "error");
    return;
  }
  openOutlookOrMailAppCompose(data.subject, data.plain);
  setMessage(
    isLikelyWindows()
      ? "Opening Outlook… If nothing happens, allow the site to open Outlook or try Outlook on the web."
      : "Opening your default mail app…",
    "success",
  );
});

outlookWebButton.addEventListener("click", () => {
  const data = composeSubjectAndPlain();
  if (!data) {
    setMessage("Generate a template before opening Outlook.", "error");
    return;
  }
  openOutlookWebCompose(data.subject, data.plain);
  setMessage("Opened Outlook on the web in a new tab.", "success");
});

outlookDraftButton.addEventListener("click", () => {
  if (!currentResult) {
    setMessage("Generate a template before opening an Outlook draft.", "error");
    return;
  }
  const subject =
    currentResult.email?.subject?.trim() || payloadFromForm().subject || "Transcript summary";
  const plain =
    currentResult.email?.body ||
    currentTemplateText ||
    emailPreview.textContent?.trim() ||
    "";
  const htmlDoc = htmlDocumentForOutlookDraft();
  const eml = buildOutlookDraftEml(subject, plain, htmlDoc);
  downloadBlob("transcript-mom-draft.eml", eml, "message/rfc822");
  setMessage(".eml saved — open the file in Outlook for formatted tables.", "success");
});

checkApi();
