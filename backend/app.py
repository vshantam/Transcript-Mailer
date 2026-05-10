from __future__ import annotations

import json
import os
import re
from html import escape
from dataclasses import dataclass
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv(Path(__file__).with_name(".env"))

HOST = os.getenv("APP_HOST", "127.0.0.1")
PORT = int(os.getenv("APP_PORT", "8000"))
LLM_TIMEOUT_SECONDS = int(os.getenv("LLM_TIMEOUT_SECONDS", "60"))

OPENAPI_SCHEMA: dict[str, Any] = {
    "openapi": "3.0.3",
    "info": {
        "title": "Transcript Mailer API",
        "version": "1.0.0",
        "description": "Summarize transcript text and generate an email template.",
    },
    "servers": [{"url": f"http://{HOST}:{PORT}"}],
    "paths": {
        "/health": {
            "get": {
                "summary": "Health check",
                "responses": {
                    "200": {
                        "description": "Backend is running",
                        "content": {
                            "application/json": {
                                "schema": {"$ref": "#/components/schemas/HealthResponse"}
                            }
                        },
                    }
                },
            }
        },
        "/summarize": {
            "post": {
                "summary": "Summarize a transcript",
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {"$ref": "#/components/schemas/SummarizeRequest"}
                        }
                    },
                },
                "responses": {
                    "200": {
                        "description": "Generated summary",
                        "content": {
                            "application/json": {
                                "schema": {"$ref": "#/components/schemas/SummaryResponse"}
                            }
                        },
                    },
                    "400": {"$ref": "#/components/responses/Error"},
                },
            }
        },
        "/generate-template": {
            "post": {
                "summary": "Summarize a transcript and generate an email template",
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "$ref": "#/components/schemas/SummarizeAndEmailRequest"
                            }
                        }
                    },
                },
                "responses": {
                    "200": {
                        "description": "Generated summary and email result",
                        "content": {
                            "application/json": {
                                "schema": {
                                    "$ref": "#/components/schemas/SummarizeAndEmailResponse"
                                }
                            }
                        },
                    },
                    "400": {"$ref": "#/components/responses/Error"},
                    "500": {"$ref": "#/components/responses/Error"},
                },
            }
        },
        "/extract-transcript": {
            "post": {
                "summary": "Extract transcript text from a .txt or .docx upload",
                "requestBody": {
                    "required": True,
                    "content": {"multipart/form-data": {"schema": {"type": "object"}}},
                },
                "responses": {
                    "200": {
                        "description": "Extracted transcript text",
                        "content": {
                            "application/json": {
                                "schema": {"type": "object"}
                            }
                        },
                    },
                    "400": {"$ref": "#/components/responses/Error"},
                },
            }
        },
    },
    "components": {
        "responses": {
            "Error": {
                "description": "Request error",
                "content": {
                    "application/json": {
                        "schema": {"$ref": "#/components/schemas/ErrorResponse"}
                    }
                },
            }
        },
        "schemas": {
            "ErrorResponse": {
                "type": "object",
                "properties": {"error": {"type": "string"}},
                "required": ["error"],
            },
            "HealthResponse": {
                "type": "object",
                "properties": {"status": {"type": "string", "example": "ok"}},
                "required": ["status"],
            },
            "SummarizeRequest": {
                "type": "object",
                "properties": {
                    "transcript": {
                        "type": "string",
                        "example": "We discussed launch timing and next steps.",
                    },
                },
                "required": ["transcript"],
            },
            "SummarizeAndEmailRequest": {
                "allOf": [
                    {"$ref": "#/components/schemas/SummarizeRequest"},
                    {
                        "type": "object",
                        "properties": {
                            "subject": {
                                "type": "string",
                                "default": "Transcript summary",
                            },
                        },
                    },
                ]
            },
            "SummaryResponse": {
                "type": "object",
                "properties": {
                    "summary": {"type": "string"},
                    "key_points": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "action_items": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "decisions": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "risks": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "open_questions": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "topics": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "meeting": {
                        "type": "object",
                        "properties": {
                            "title": {"type": "string"},
                            "date_time": {"type": "string"},
                            "total_expected": {"type": "string"},
                            "total_present": {"type": "string"},
                            "absent": {"type": "string"},
                            "recorded_by": {"type": "string"},
                        },
                    },
                    "mom_items": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "topic_discussed": {"type": "string"},
                                "key_points_decisions": {"type": "string"},
                                "action_item": {"type": "string"},
                                "owner": {"type": "string"},
                                "eta": {"type": "string"},
                                "recorded_on": {"type": "string"},
                                "status": {"type": "string"},
                            },
                        },
                    },
                    "sentence_count": {"type": "integer"},
                    "word_count": {"type": "integer"},
                },
                "required": [
                    "summary",
                    "key_points",
                    "action_items",
                    "decisions",
                    "risks",
                    "open_questions",
                    "topics",
                    "meeting",
                    "mom_items",
                    "sentence_count",
                    "word_count",
                ],
            },
            "SummarizeAndEmailResponse": {
                "allOf": [
                    {"$ref": "#/components/schemas/SummaryResponse"},
                    {
                        "type": "object",
                        "properties": {
                            "email": {
                                "type": "object",
                                "properties": {
                                    "subject": {"type": "string"},
                                    "body": {"type": "string"},
                                    "html_body": {"type": "string"},
                                },
                                "required": [
                                    "subject",
                                    "body",
                                    "html_body",
                                ],
                            }
                        },
                        "required": ["email"],
                    },
                ]
            },
        },
    },
}

SWAGGER_HTML = """<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>Transcript Mailer API Docs</title>
    <link rel="stylesheet" href="https://unpkg.com/swagger-ui-dist@5/swagger-ui.css" />
  </head>
  <body>
    <div id="swagger-ui"></div>
    <script src="https://unpkg.com/swagger-ui-dist@5/swagger-ui-bundle.js"></script>
    <script>
      window.ui = SwaggerUIBundle({
        url: "/openapi.json",
        dom_id: "#swagger-ui",
        presets: [SwaggerUIBundle.presets.apis],
        layout: "BaseLayout"
      });
    </script>
  </body>
</html>
"""

STOP_WORDS = {
    "a",
    "about",
    "after",
    "again",
    "all",
    "also",
    "am",
    "an",
    "and",
    "any",
    "are",
    "as",
    "at",
    "be",
    "because",
    "been",
    "but",
    "by",
    "can",
    "could",
    "did",
    "do",
    "does",
    "for",
    "from",
    "had",
    "has",
    "have",
    "he",
    "her",
    "here",
    "him",
    "his",
    "how",
    "i",
    "if",
    "in",
    "into",
    "is",
    "it",
    "its",
    "just",
    "like",
    "me",
    "more",
    "my",
    "no",
    "not",
    "of",
    "on",
    "or",
    "our",
    "out",
    "over",
    "so",
    "some",
    "than",
    "that",
    "the",
    "their",
    "them",
    "then",
    "there",
    "they",
    "this",
    "to",
    "up",
    "was",
    "we",
    "were",
    "what",
    "when",
    "where",
    "which",
    "who",
    "will",
    "with",
    "you",
    "your",
}

TRANSCRIPT_ANALYSIS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "summary": {
            "type": "string",
            "description": "A concise overall summary of the transcript.",
        },
        "key_points": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Important points a reader should remember.",
        },
        "action_items": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Concrete next steps, including owner or timing when present.",
        },
        "decisions": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Decisions or agreements made in the transcript.",
        },
        "risks": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Risks, blockers, concerns, or unresolved dependencies.",
        },
        "open_questions": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Questions that remain unanswered.",
        },
        "topics": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Short topic labels covered by the transcript.",
        },
        "meeting": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "title": {
                    "type": "string",
                    "description": "Meeting topic/title. Use an empty string if unknown.",
                },
                "date_time": {
                    "type": "string",
                    "description": "Meeting date and time. Use an empty string if unknown.",
                },
                "total_expected": {
                    "type": "string",
                    "description": "Expected attendee count/list. Use an empty string if unknown.",
                },
                "total_present": {
                    "type": "string",
                    "description": "Present attendee count/list. Use an empty string if unknown.",
                },
                "absent": {
                    "type": "string",
                    "description": "Absent attendee count/list. Use an empty string if unknown.",
                },
                "recorded_by": {
                    "type": "string",
                    "description": "Person who recorded/prepared the MoM. Use an empty string if unknown.",
                },
            },
            "required": [
                "title",
                "date_time",
                "total_expected",
                "total_present",
                "absent",
                "recorded_by",
            ],
        },
        "mom_items": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "topic_discussed": {"type": "string"},
                    "key_points_decisions": {"type": "string"},
                    "action_item": {"type": "string"},
                    "owner": {"type": "string"},
                    "eta": {"type": "string"},
                    "recorded_on": {"type": "string"},
                    "status": {"type": "string"},
                },
                "required": [
                    "topic_discussed",
                    "key_points_decisions",
                    "action_item",
                    "owner",
                    "eta",
                    "recorded_on",
                    "status",
                ],
            },
            "description": "Rows for the MoM table, grouped by topic discussed.",
        },
    },
    "required": [
        "summary",
        "key_points",
        "action_items",
        "decisions",
        "risks",
        "open_questions",
        "topics",
        "meeting",
        "mom_items",
    ],
}


@dataclass
class AzureOpenAIConfig:
    endpoint: str
    api_key: str
    deployment_name: str
    model_name: str
    embedding_deployment_name: str
    embedding_model_name: str


class ApiError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


def sentences_from(text: str) -> list[str]:
    normalized = re.sub(r"\s+", " ", text.strip())
    if not normalized:
        return []

    parts = re.split(r"(?<=[.!?])\s+", normalized)
    if len(parts) == 1:
        chunks = re.split(r"\s*(?:\n|;|\s-\s)\s*", normalized)
        parts = chunks if len(chunks) > 1 else [normalized]

    return [part.strip() for part in parts if part.strip()]


def words_from(text: str) -> list[str]:
    return [
        word
        for word in re.findall(r"[a-zA-Z][a-zA-Z'-]{2,}", text.lower())
        if word not in STOP_WORDS
    ]


def summarize_transcript(text: str) -> dict[str, Any]:
    sentences = sentences_from(text)
    if not sentences:
        raise ApiError(400, "Transcript text is required.")

    analysis = analyze_transcript_with_llm(text)

    return {
        **analysis,
        "sentence_count": len(sentences),
        "word_count": len(re.findall(r"\S+", text)),
    }


def analyze_transcript_with_llm(text: str) -> dict[str, Any]:
    config = load_azure_openai_config()
    client = OpenAI(
        base_url=azure_openai_base_url(config.endpoint),
        api_key=config.api_key,
    )

    try:
        completion = client.chat.completions.create(
            model=config.deployment_name,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You analyze meeting or call transcripts. Extract only information "
                        "grounded in the transcript. If a section has no support in the "
                        "transcript, return an empty array for that section. Write the summary "
                        "as a useful email-ready overview without imposing a sentence limit. "
                        "Format the result as minutes of meeting "
                        "for business circulation. Build MoM rows by grouping the discussion "
                        "into agenda topics. For each MoM row, capture key points and decisions "
                        "together, then the specific action item, owner, ETA, recorded date, "
                        "and status. Use 'Open' as status for pending action items unless the "
                        "transcript says otherwise. Use empty strings for unknown MoM fields."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        "Analyze this transcript and generate an email template-ready "
                        f"minutes-of-meeting output.\n\nTranscript:\n{text}"
                    ),
                },
            ],
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": "transcript_analysis",
                    "strict": True,
                    "schema": TRANSCRIPT_ANALYSIS_SCHEMA,
                },
            },
            timeout=LLM_TIMEOUT_SECONDS,
        )
    except Exception as error:
        raise ApiError(500, f"LLM request failed: {error}") from error

    message = completion.choices[0].message
    output_text = message.content or ""
    try:
        analysis = json.loads(output_text)
    except (TypeError, ValueError, json.JSONDecodeError) as error:
        raise ApiError(500, "LLM returned an unreadable analysis response.") from error

    return normalize_analysis(analysis)


def load_azure_openai_config() -> AzureOpenAIConfig:
    required = {
        "AZURE_OPENAI_ENDPOINT": os.getenv("AZURE_OPENAI_ENDPOINT", "").strip(),
        "AZURE_OPENAI_API_KEY": os.getenv("AZURE_OPENAI_API_KEY", "").strip(),
        "AZURE_OPENAI_DEPLOYMENT_NAME": os.getenv(
            "AZURE_OPENAI_DEPLOYMENT_NAME", ""
        ).strip(),
    }
    missing = [key for key, value in required.items() if not value]
    if missing:
        raise ApiError(
            400,
            "Azure OpenAI is not configured. Missing: " + ", ".join(missing),
        )

    placeholders = {
        "AZURE_OPENAI_ENDPOINT": "https://your-resource.openai.azure.com",
        "AZURE_OPENAI_API_KEY": "your-azure-openai-key",
        "AZURE_OPENAI_DEPLOYMENT_NAME": "your-chat-deployment-name",
    }
    placeholder_keys = [
        key
        for key, placeholder in placeholders.items()
        if required[key] == placeholder
        or required[key] == f"{placeholder}/openai/v1"
    ]
    if placeholder_keys:
        raise ApiError(
            400,
            "Azure OpenAI is not configured. Replace placeholder values for: "
            + ", ".join(placeholder_keys),
        )

    return AzureOpenAIConfig(
        endpoint=required["AZURE_OPENAI_ENDPOINT"].rstrip("/"),
        api_key=required["AZURE_OPENAI_API_KEY"],
        deployment_name=required["AZURE_OPENAI_DEPLOYMENT_NAME"],
        model_name=os.getenv("AZURE_OPENAI_MODEL_NAME", "").strip(),
        embedding_deployment_name=os.getenv(
            "AZURE_OPENAI_EMBEDDING_DEPLOYMENT_NAME", ""
        ).strip(),
        embedding_model_name=os.getenv(
            "AZURE_OPENAI_EMBEDDING_MODEL_NAME", ""
        ).strip(),
    )


def azure_openai_base_url(endpoint: str) -> str:
    clean_endpoint = endpoint.rstrip("/")
    if clean_endpoint.endswith("/openai/v1"):
        return clean_endpoint
    return f"{clean_endpoint}/openai/v1"


def normalize_analysis(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ApiError(500, "LLM analysis response must be a JSON object.")

    normalized: dict[str, Any] = {}
    normalized["summary"] = str(value.get("summary", "")).strip()
    if not normalized["summary"]:
        raise ApiError(500, "LLM analysis response did not include a summary.")

    for key in (
        "key_points",
        "action_items",
        "decisions",
        "risks",
        "open_questions",
        "topics",
    ):
        items = value.get(key, [])
        if not isinstance(items, list):
            items = []
        normalized[key] = [str(item).strip() for item in items if str(item).strip()]

    meeting = value.get("meeting", {})
    if not isinstance(meeting, dict):
        meeting = {}
    normalized["meeting"] = {
        key: str(meeting.get(key, "")).strip()
        for key in (
            "title",
            "date_time",
            "total_expected",
            "total_present",
            "absent",
            "recorded_by",
        )
    }

    mom_items = value.get("mom_items", [])
    if not isinstance(mom_items, list):
        mom_items = []
    normalized["mom_items"] = [
        normalize_mom_item(item) for item in mom_items if isinstance(item, dict)
    ]
    if not normalized["mom_items"]:
        normalized["mom_items"] = fallback_mom_items(normalized)

    return normalized


def normalize_mom_item(item: dict[str, Any]) -> dict[str, str]:
    normalized = {
        key: str(item.get(key, "")).strip()
        for key in (
            "topic_discussed",
            "key_points_decisions",
            "action_item",
            "owner",
            "eta",
            "recorded_on",
            "status",
        )
    }
    if normalized["action_item"] and not normalized["status"]:
        normalized["status"] = "Open"
    return normalized


def fallback_mom_items(summary: dict[str, Any]) -> list[dict[str, str]]:
    topics = summary.get("topics") or ["General Discussion"]
    key_points = summary.get("key_points") or [summary["summary"]]
    action_items = summary.get("action_items") or [""]
    recorded_on = date.today().strftime("%d-%b-%y")
    rows: list[dict[str, str]] = []
    max_rows = max(len(topics), len(action_items), 1)
    for index in range(max_rows):
        rows.append(
            {
                "topic_discussed": str(topics[index % len(topics)]),
                "key_points_decisions": str(key_points[index % len(key_points)]),
                "action_item": str(action_items[index % len(action_items)]),
                "owner": "",
                "eta": "",
                "recorded_on": recorded_on,
                "status": "Open" if action_items[index % len(action_items)] else "",
            }
        )
    return rows


def email_body(transcript: str, summary: dict[str, Any]) -> str:
    meeting = summary.get("meeting", {})
    lines = [
        mom_title(summary),
        "",
        "Meeting Details",
        f"Meeting Topic: {meeting.get('title') or 'Not specified'}",
        f"Date & Time: {meeting.get('date_time') or 'Not specified'}",
        f"Total Expected: {meeting.get('total_expected') or 'Not specified'}",
        f"Total Present: {meeting.get('total_present') or 'Not specified'}",
        f"Absent: {meeting.get('absent') or 'Not specified'}",
        f"Recorded by: {meeting.get('recorded_by') or 'Not specified'}",
        "",
        "Overall Summary:",
        summary.get("summary", ""),
        "",
        "MoM:",
        "No. | Topic Discussed | Key Points & Decisions | Action Item | Owner | ETA | Recorded on | Status",
    ]
    for index, item in enumerate(summary.get("mom_items", []), start=1):
        lines.append(
            " | ".join(
                [
                    str(index),
                    item.get("topic_discussed", ""),
                    item.get("key_points_decisions", ""),
                    item.get("action_item", ""),
                    item.get("owner", ""),
                    item.get("eta", ""),
                    item.get("recorded_on", ""),
                    item.get("status", ""),
                ]
            )
        )
    return "\n".join(lines)


# Grid styling: Outlook uses Word HTML — needs bgcolor on every cell + explicit borders;
# thead/th backgrounds are often dropped; use td + tbody only.
_MOM_BORDER = "#334155"
_MOM_HEADER_FILL = "#24a7d8"
_MOM_TITLE_FILL = "#1f9bd1"
_MOM_LABEL_FILL = "#e8f4fc"
_MOM_BODY_FILL = "#FFFFFF"


def _mom_table_open(*, font_size: str = "13px") -> str:
    return (
        f'<table role="presentation" width="100%" border="1" cellspacing="0" cellpadding="6" '
        f'bordercolor="{_MOM_BORDER}" '
        f'style="border-collapse:collapse;mso-table-lspace:0pt;mso-table-rspace:0pt;'
        f'border:1pt solid {_MOM_BORDER};font-size:{font_size};">'
    )


def _mom_outlook_cell_style(
    fill: str,
    *,
    bold: bool = False,
    padding: str = "6px",
    font_size: str | None = None,
) -> str:
    """Explicit sides + bgcolor duplicate — Outlook ignores shorthand border/background often."""
    parts = [
        f"border-top:1pt solid {_MOM_BORDER}",
        f"border-right:1pt solid {_MOM_BORDER}",
        f"border-bottom:1pt solid {_MOM_BORDER}",
        f"border-left:1pt solid {_MOM_BORDER}",
        f"padding:{padding}",
        "vertical-align:top",
        f"background-color:{fill}",
        f"mso-border-alt:solid {_MOM_BORDER} .75pt",
        "mso-padding-alt:6px 6px 6px 6px",
    ]
    if bold:
        parts.extend(["font-weight:bold", "color:#111827"])
    if font_size:
        parts.append(f"font-size:{font_size}")
    return ";".join(parts) + ";"


def _mom_td(
    fill: str,
    inner_html: str,
    *,
    bold: bool = False,
    padding: str = "6px",
    font_size: str | None = None,
    align: str | None = None,
    colspan: int | None = None,
) -> str:
    bits = []
    if colspan is not None:
        bits.append(f'colspan="{colspan}"')
    bits.append(f'bgcolor="{fill}"')
    if align:
        bits.append(f'align="{align}"')
    bits.append(f'style="{_mom_outlook_cell_style(fill, bold=bold, padding=padding, font_size=font_size)}"')
    open_tag = "<td " + " ".join(bits) + ">"
    return f"{open_tag}{inner_html}</td>"


def mom_html_row(index: int, item: dict[str, str]) -> str:
    cells = [
        str(index),
        item.get("topic_discussed", ""),
        item.get("key_points_decisions", ""),
        item.get("action_item", ""),
        item.get("owner", ""),
        item.get("eta", ""),
        item.get("recorded_on", ""),
        item.get("status", ""),
    ]
    return "<tr>" + "".join(_mom_td(_MOM_BODY_FILL, html_text(cell)) for cell in cells) + "</tr>"


def email_html_body(transcript: str, summary: dict[str, Any]) -> str:
    meeting = summary.get("meeting", {})
    detail_rows = [
        ("Meeting Topic", meeting.get("title") or "Not specified"),
        ("Date & Time", meeting.get("date_time") or "Not specified"),
        ("Total Expected", meeting.get("total_expected") or "Not specified"),
        ("Total Present", meeting.get("total_present") or "Not specified"),
        ("Absent", meeting.get("absent") or "Not specified"),
        ("Recorded by", meeting.get("recorded_by") or "Not specified"),
    ]
    details_html = "\n".join(
        "<tr>"
        + _mom_td(
            _MOM_LABEL_FILL,
            html_text(label),
            bold=True,
            align="left",
        )
        + _mom_td(_MOM_BODY_FILL, html_text(value))
        + "</tr>"
        for label, value in detail_rows
    )
    mom_rows = "\n".join(
        mom_html_row(index, item)
        for index, item in enumerate(summary.get("mom_items", []), start=1)
    )
    title_bar = _mom_td(
        _MOM_TITLE_FILL,
        html_text(mom_title(summary)),
        bold=True,
        padding="8px",
        font_size="14px",
        align="left",
        colspan=2,
    )
    col_heads = [
        "#",
        "Topic Discussed",
        "Key Points &amp; Decisions",
        "Action Item",
        "Owner",
        "ETA",
        "Recorded on",
        "Status",
    ]
    head_cells = "".join(
        _mom_td(_MOM_HEADER_FILL, h, bold=True) for h in col_heads
    )
    return f"""<!doctype html>
<html xmlns:o="urn:schemas-microsoft-com:office:office">
  <head>
    <meta charset="utf-8" />
    <meta http-equiv="Content-Type" content="text/html; charset=utf-8" />
    <!--[if gte mso 9]><xml>
      <o:OfficeDocumentSettings><o:PixelsPerInch>96</o:PixelsPerInch></o:OfficeDocumentSettings>
    </xml><![endif]-->
    <style type="text/css">
      body {{ margin:12px; font-family: Arial, sans-serif; color:#1f2933; }}
      h2 {{ margin:0 0 12px 0; font-size:18px; color:#111827; }}
      table {{ mso-cellspacing:0; }}
      td {{ mso-line-height-rule:exactly; }}
    </style>
  </head>
  <body>
    <h2>{html_text(mom_title(summary))}</h2>
    {_mom_table_open()}
      <tbody>
      <tr>{title_bar}</tr>
      {details_html}
      </tbody>
    </table>
    <p style="font-size:13px;line-height:1.55;margin:14px 0 12px 0;">
      <strong>Overall Summary:</strong> {html_text(summary.get("summary", ""))}
    </p>
    {_mom_table_open(font_size="12px")}
      <tbody>
      <tr>{head_cells}</tr>
      {mom_rows}
      </tbody>
    </table>
  </body>
</html>"""


def mom_title(summary: dict[str, Any]) -> str:
    meeting = summary.get("meeting", {})
    title = str(meeting.get("title") or "Meeting").strip()
    return f"{title} MoM"


def html_text(value: Any) -> str:
    return escape(str(value)).replace("\n", "<br>")


def _ppt_trim(text: Any, max_len: int = 420) -> str:
    s = str(text or "").strip().replace("\r\n", "\n").replace("\r", "\n")
    if len(s) <= max_len:
        return s
    return s[: max_len - 1].rstrip() + "…"


def _ppt_blank_layout(prs: Any) -> Any:
    for layout in prs.slide_layouts:
        name = (str(layout.name) if layout.name else "").strip().lower()
        if name == "blank":
            return layout
    return prs.slide_layouts[-1]


def export_summary_to_pptx_bytes(data: dict[str, Any]) -> bytes:
    """Build a .pptx from the same structured payload /generate-template returns."""
    from io import BytesIO

    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.text import MSO_VERTICAL_ANCHOR
    from pptx.util import Inches, Pt

    EMU_PER_INCH = 914400

    meeting = data.get("meeting") if isinstance(data.get("meeting"), dict) else {}
    email = data.get("email") if isinstance(data.get("email"), dict) else {}
    subject = str(email.get("subject") or "Transcript summary").strip()
    mom_items = data.get("mom_items")
    if not isinstance(mom_items, list):
        mom_items = []

    header_fill = RGBColor(36, 167, 216)
    header_text = RGBColor(17, 24, 39)

    prs = Presentation()

    slide = prs.slides.add_slide(prs.slide_layouts[0])
    slide.shapes.title.text = mom_title(data)
    if len(slide.placeholders) > 1:
        slide.placeholders[1].text = subject

    slide = prs.slides.add_slide(prs.slide_layouts[1])
    slide.shapes.title.text = "Meeting details"
    tf = slide.placeholders[1].text_frame
    tf.word_wrap = True
    detail_pairs = [
        ("Meeting topic", meeting.get("title") or "Not specified"),
        ("Date & time", meeting.get("date_time") or "Not specified"),
        ("Total expected", meeting.get("total_expected") or "Not specified"),
        ("Total present", meeting.get("total_present") or "Not specified"),
        ("Absent", meeting.get("absent") or "Not specified"),
        ("Recorded by", meeting.get("recorded_by") or "Not specified"),
    ]
    tf.clear()
    for idx, (label, val) in enumerate(detail_pairs):
        line = f"{label}: {val}"
        if idx == 0:
            p = tf.paragraphs[0]
            p.text = line
        else:
            p = tf.add_paragraph()
            p.text = line
        p.level = 0
        p.font.size = Pt(14)

    slide = prs.slides.add_slide(prs.slide_layouts[1])
    slide.shapes.title.text = "Overall summary"
    tf = slide.placeholders[1].text_frame
    tf.word_wrap = True
    tf.clear()
    summary_body = _ppt_trim(data.get("summary"), max_len=2800) or "(No summary)"
    p_sum = tf.paragraphs[0]
    p_sum.text = summary_body
    p_sum.font.size = Pt(12)

    slide = prs.slides.add_slide(_ppt_blank_layout(prs))
    slide_w = prs.slide_width
    slide_h = prs.slide_height

    margin_x_e = int(0.42 * EMU_PER_INCH)
    margin_bottom_e = int(0.38 * EMU_PER_INCH)
    title_top_e = int(0.2 * EMU_PER_INCH)
    title_h_e = int(0.5 * EMU_PER_INCH)
    title_table_gap_e = int(0.1 * EMU_PER_INCH)

    inner_w = slide_w - 2 * margin_x_e
    table_top_e = title_top_e + title_h_e + title_table_gap_e
    table_h = max(slide_h - table_top_e - margin_bottom_e, int(0.9 * EMU_PER_INCH))

    title_box = slide.shapes.add_textbox(
        margin_x_e,
        title_top_e,
        inner_w,
        title_h_e,
    )
    title_box.text_frame.text = "Minutes of meeting"
    title_box.text_frame.paragraphs[0].font.size = Pt(20)
    title_box.text_frame.paragraphs[0].font.bold = True

    headers = [
        "#",
        "Topic discussed",
        "Key points & decisions",
        "Action item",
        "Owner",
        "ETA",
        "Recorded on",
        "Status",
    ]
    rows_data = mom_items if mom_items else [{}]
    rows_count = 1 + len(rows_data)
    cols_count = len(headers)

    tbl_shape = slide.shapes.add_table(
        rows_count,
        cols_count,
        margin_x_e,
        table_top_e,
        inner_w,
        table_h,
    )
    tbl = tbl_shape.table

    # Column share of full inner width (sums to 1.0)
    col_fracs = [0.04, 0.13, 0.28, 0.12, 0.1, 0.08, 0.1, 0.15]
    w_assigned = 0
    for j in range(cols_count - 1):
        cw = int(inner_w * col_fracs[j])
        tbl.columns[j].width = cw
        w_assigned += cw
    tbl.columns[cols_count - 1].width = max(inner_w - w_assigned, int(0.35 * EMU_PER_INCH))

    n_body = max(rows_count - 1, 1)
    header_row_share = 0.13 if rows_count <= 8 else 0.11 if rows_count <= 14 else 0.09
    hdr_h = max(int(table_h * header_row_share), int(0.32 * EMU_PER_INCH))
    body_pool = max(table_h - hdr_h, int(0.25 * EMU_PER_INCH * n_body))
    base_body_h = body_pool // n_body
    remainder = body_pool - base_body_h * n_body
    tbl.rows[0].height = hdr_h
    for r in range(1, rows_count):
        extra = 1 if (r - 1) < remainder else 0
        tbl.rows[r].height = base_body_h + extra

    hdr_pt = Pt(10) if rows_count <= 10 else Pt(9)
    body_pt = Pt(9) if rows_count <= 8 else Pt(8) if rows_count <= 14 else Pt(7)
    small_margin = int(0.04 * EMU_PER_INCH)

    for j, hdr in enumerate(headers):
        cell = tbl.cell(0, j)
        cell.text = hdr
        fill = cell.fill
        fill.solid()
        fill.fore_color.rgb = header_fill
        ctf = cell.text_frame
        ctf.word_wrap = True
        ctf.margin_left = ctf.margin_right = ctf.margin_top = ctf.margin_bottom = small_margin
        for paragraph in ctf.paragraphs:
            paragraph.font.bold = True
            paragraph.font.size = hdr_pt
            paragraph.font.color.rgb = header_text

    for ri, item in enumerate(rows_data):
        if not isinstance(item, dict):
            item = {}
        vals = [
            str(ri + 1),
            _ppt_trim(item.get("topic_discussed", ""), 420),
            _ppt_trim(item.get("key_points_decisions", ""), 600),
            _ppt_trim(item.get("action_item", ""), 420),
            _ppt_trim(item.get("owner", ""), 120),
            _ppt_trim(item.get("eta", ""), 120),
            _ppt_trim(item.get("recorded_on", ""), 120),
            _ppt_trim(item.get("status", ""), 120),
        ]
        for ci, val in enumerate(vals):
            cell = tbl.cell(ri + 1, ci)
            cell.text = val
            ctf = cell.text_frame
            ctf.word_wrap = True
            ctf.margin_left = ctf.margin_right = ctf.margin_top = ctf.margin_bottom = small_margin
            ctf.vertical_anchor = MSO_VERTICAL_ANCHOR.MIDDLE
            for paragraph in ctf.paragraphs:
                paragraph.font.size = body_pt

    buf = BytesIO()
    prs.save(buf)
    return buf.getvalue()


def transcript_from_upload(filename: str, content: bytes) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix == ".txt":
        return decode_text_file(content)
    if suffix == ".docx":
        return extract_docx_text(content)
    if suffix == ".doc":
        raise ApiError(400, "Legacy .doc files are not supported. Upload .docx or .txt.")
    raise ApiError(400, "Unsupported file type. Upload a .docx or .txt transcript.")


def decode_text_file(content: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-16", "latin-1"):
        try:
            text = content.decode(encoding).strip()
        except UnicodeDecodeError:
            continue
        if text:
            return text
    raise ApiError(400, "Uploaded text file is empty or unreadable.")


def extract_docx_text(content: bytes) -> str:
    try:
        with ZipFile(BytesIO(content)) as archive:
            xml_bytes = archive.read("word/document.xml")
    except KeyError as error:
        raise ApiError(400, "Uploaded .docx does not contain readable document text.") from error
    except BadZipFile as error:
        raise ApiError(400, "Uploaded file is not a valid .docx document.") from error

    try:
        root = ElementTree.fromstring(xml_bytes)
    except ElementTree.ParseError as error:
        raise ApiError(400, "Uploaded .docx document text could not be parsed.") from error

    namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    paragraphs: list[str] = []
    for paragraph in root.iter(f"{namespace}p"):
        text = "".join(node.text or "" for node in paragraph.iter(f"{namespace}t")).strip()
        if text:
            paragraphs.append(text)
    transcript = "\n".join(paragraphs).strip()
    if not transcript:
        raise ApiError(400, "Uploaded .docx did not include any readable text.")
    return transcript


def parse_multipart_file(content_type: str, body: bytes) -> tuple[str, bytes]:
    match = re.search(r'boundary="?([^";]+)"?', content_type)
    if not match:
        raise ApiError(400, "Multipart upload is missing a boundary.")

    boundary = b"--" + match.group(1).encode("utf-8")
    for part in body.split(boundary):
        part = part.strip(b"\r\n")
        if not part or part == b"--" or b"\r\n\r\n" not in part:
            continue
        raw_headers, content = part.split(b"\r\n\r\n", 1)
        headers = raw_headers.decode("utf-8", errors="replace")
        if 'name="file"' not in headers:
            continue
        filename_match = re.search(r'filename="([^"]*)"', headers)
        filename = filename_match.group(1).strip() if filename_match else ""
        if not filename:
            raise ApiError(400, "Uploaded file must include a filename.")
        return filename, content.rstrip(b"\r\n")

    raise ApiError(400, "Upload must include a file field named 'file'.")


class Handler(BaseHTTPRequestHandler):
    def do_OPTIONS(self) -> None:
        self.send_empty(204)

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/health":
            self.send_json(200, {"status": "ok"})
            return
        if path == "/openapi.json":
            self.send_json(200, OPENAPI_SCHEMA)
            return
        if path in {"/docs", "/docs/"}:
            self.send_html(200, SWAGGER_HTML)
            return
        self.send_json(404, {"error": "Not found"})

    def do_POST(self) -> None:
        try:
            path = urlparse(self.path).path
            if path == "/extract-transcript":
                self.handle_extract_transcript()
                return
            data = self.read_json()
            if path == "/export-pptx":
                self.handle_export_pptx(data)
                return
            if path == "/summarize":
                self.handle_summarize(data)
                return
            if path in {"/generate-template", "/summarize-and-email"}:
                self.handle_summarize_and_email(data)
                return
            self.send_json(404, {"error": "Not found"})
        except ApiError as error:
            self.send_json(error.status, {"error": error.message})
        except Exception as error:  # pragma: no cover - keeps API failures readable.
            self.send_json(500, {"error": f"Unexpected server error: {error}"})

    def handle_summarize(self, data: dict[str, Any]) -> None:
        transcript = str(data.get("transcript", "")).strip()
        self.send_json(200, summarize_transcript(transcript))

    def handle_summarize_and_email(self, data: dict[str, Any]) -> None:
        transcript = str(data.get("transcript", "")).strip()
        subject = str(data.get("subject", "Transcript summary")).strip()

        summary = summarize_transcript(transcript)
        body = email_body(transcript, summary)
        html_body = email_html_body(transcript, summary)

        self.send_json(
            200,
            {
                **summary,
                "email": {
                    "subject": subject or "Transcript summary",
                    "body": body,
                    "html_body": html_body,
                },
            },
        )

    def handle_extract_transcript(self) -> None:
        content_type = self.headers.get("Content-Type", "")
        if not content_type.startswith("multipart/form-data"):
            raise ApiError(400, "Upload must use multipart/form-data.")
        length = int(self.headers.get("Content-Length", "0"))
        if length == 0:
            raise ApiError(400, "Uploaded file is required.")
        filename, content = parse_multipart_file(content_type, self.rfile.read(length))
        transcript = transcript_from_upload(filename, content)
        self.send_json(200, {"filename": filename, "transcript": transcript})

    def handle_export_pptx(self, data: dict[str, Any]) -> None:
        if not isinstance(data.get("email"), dict):
            raise ApiError(400, "Send the generated template JSON from this app (missing email).")
        try:
            pptx_bytes = export_summary_to_pptx_bytes(data)
        except Exception as exc:
            raise ApiError(500, f"Could not build PowerPoint file: {exc}") from exc
        self.send_bytes(
            200,
            pptx_bytes,
            "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            "transcript-mom.pptx",
        )

    def read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length == 0:
            return {}
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            raise ApiError(400, "Request body must be valid JSON.")
        if not isinstance(data, dict):
            raise ApiError(400, "Request body must be a JSON object.")
        return data

    def send_empty(self, status: int) -> None:
        self.send_response(status)
        self.add_cors_headers()
        self.end_headers()

    def send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.add_cors_headers()
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_html(self, status: int, html: str) -> None:
        body = html.encode("utf-8")
        self.send_response(status)
        self.add_cors_headers()
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_bytes(
        self,
        status: int,
        body: bytes,
        content_type: str,
        attachment_filename: str | None = None,
    ) -> None:
        self.send_response(status)
        self.add_cors_headers()
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        if attachment_filename:
            safe = attachment_filename.replace('"', "").replace("\r", "").replace("\n", "")
            self.send_header("Content-Disposition", f'attachment; filename="{safe}"')
        self.end_headers()
        self.wfile.write(body)

    def add_cors_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def log_message(self, format: str, *args: Any) -> None:
        print(f"{self.address_string()} - {format % args}")


def main() -> None:
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Backend running at http://{HOST}:{PORT}")
    server.serve_forever()


if __name__ == "__main__":
    main()
