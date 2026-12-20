"""Due-diligence report generation (HTML, PDF, JSON, CSV evidence register, BODS v0.4 JSON)."""

from __future__ import annotations

import csv
import io
import json
from datetime import UTC, datetime
from typing import Any

from jinja2 import Environment, select_autoescape

_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>Corporate Due Diligence Report — {{ company_name }} ({{ company_number }})</title>
  <style>
    body { font-family: Arial, sans-serif; color: #0f172a; margin: 32px; line-height: 1.5; font-size: 13px; }
    h1 { font-size: 22px; border-bottom: 2px solid #0f172a; padding-bottom: 8px; }
    h2 { font-size: 16px; margin-top: 24px; color: #1e293b; border-bottom: 1px solid #cbd5e1; padding-bottom: 4px; }
    .disclaimer { background: #fef3c7; border: 1px solid #f59e0b; padding: 12px; border-radius: 6px; margin: 16px 0; }
    .draft-banner { background: #fee2e2; border: 2px dashed #dc2626; color: #991b1b; padding: 10px 14px; font-weight: bold; text-align: center; margin-bottom: 16px; border-radius: 6px; }
    table { width: 100%; border-collapse: collapse; margin: 12px 0; font-size: 12px; }
    th, td { border: 1px solid #cbd5e1; padding: 6px 8px; text-align: left; vertical-align: top; }
    th { background: #f1f5f9; }
    .ev-ref { font-family: monospace; font-size: 11px; color: #0369a1; text-decoration: none; }
    .badge { display: inline-block; padding: 2px 6px; border-radius: 4px; font-size: 11px; font-weight: bold; }
    .sev-high { background: #fee2e2; color: #991b1b; }
    .sev-medium { background: #fef3c7; color: #92400e; }
    .sev-low { background: #e0f2fe; color: #075985; }
  </style>
</head>
<body>
  {% if status == 'pending_review' %}
  <div class="draft-banner">DRAFT — PENDING MANDATORY HUMAN REVIEW (NOT FOR FINAL COMPLIANCE RELEASE)</div>
  {% endif %}

  <h1>Corporate Due Diligence Report: {{ company_name }} ({{ company_number }})</h1>
  <p><strong>Investigation ID:</strong> {{ investigation_id }} | <strong>Generated:</strong> {{ generated_at }} | <strong>Status:</strong> {{ status }}</p>

  <div class="disclaimer">
    <strong>Investigative Aid Disclaimer:</strong> This report is generated from public-register and configured screening data as an investigative aid. It is NOT a legal determination, regulatory filing, or automated compliance approval/rejection. Mandatory human review is required.
  </div>

  <h2>1. Executive Summary</h2>
  <p>{{ executive_summary }}</p>

  <h2>2. Investigated Entity</h2>
  <p><strong>Name:</strong> {{ profile.get('company_name', company_name) }} | <strong>Number:</strong> {{ company_number }} | <strong>Status:</strong> {{ profile.get('company_status', 'unknown') }} | <strong>Type:</strong> {{ profile.get('type', 'unknown') }} | <strong>Incorporated:</strong> {{ profile.get('date_of_creation', 'unknown') }}</p>

  <h2>3. Ownership &amp; Control</h2>
  <p>Nodes in ownership graph: {{ ownership.get('nodes', []) | length }} | Edges: {{ ownership.get('edges', []) | length }}</p>
  {% if ownership.get('warnings') %}
  <ul>{% for w in ownership.get('warnings', []) %}<li><strong>{{ w.get('code') }}:</strong> {{ w.get('message') }}</li>{% endfor %}</ul>
  {% endif %}

  <h2>4. Directors &amp; Officers ({{ officers.get('items', []) | length }})</h2>
  {% if officers.get('items') %}
  <table>
    <thead><tr><th>Name</th><th>Role</th><th>Appointed</th><th>Resigned</th><th>Nationality</th></tr></thead>
    <tbody>
      {% for o in officers.get('items', [])[:50] %}
      <tr><td>{{ o.get('name', '') }}</td><td>{{ o.get('officer_role', '') }}</td><td>{{ o.get('appointed_on', '') }}</td><td>{{ o.get('resigned_on', 'Active') }}</td><td>{{ o.get('nationality', '') }}</td></tr>
      {% endfor %}
    </tbody>
  </table>
  {% endif %}

  <h2>5. Connected Entities ({{ connected_entities.get('connected_companies', []) | length }})</h2>
  {% if connected_entities.get('connected_companies') %}
  <table>
    <thead><tr><th>Company Name</th><th>Number</th><th>Status</th><th>Shared Officers</th></tr></thead>
    <tbody>
      {% for c in connected_entities.get('connected_companies', [])[:50] %}
      <tr><td>{{ c.get('company_name', '') }}</td><td>{{ c.get('company_number', '') }}</td><td>{{ c.get('company_status', '') }}</td><td>{{ c.get('shared_officers', []) | length }}</td></tr>
      {% endfor %}
    </tbody>
  </table>
  {% endif %}

  <h2>6. Sanctions Screening</h2>
  <p>Screened subjects: {{ screening.get('sanctions', []) | length }} (Watchlist records loaded: {{ screening.get('sanctions_records_loaded', 0) }})</p>
  <table>
    <thead><tr><th>Subject</th><th>Status</th><th>Top Candidate</th><th>List</th><th>Score</th></tr></thead>
    <tbody>
      {% for s in screening.get('sanctions', []) %}
      {% set top = s.get('candidates', [{}])[0] if s.get('candidates') else {} %}
      <tr><td>{{ s.get('subject_name', '') }}</td><td>{{ s.get('status', '') }}</td><td>{{ top.get('candidate_name', '—') }}</td><td>{{ top.get('source_list', '—') }}</td><td>{{ top.get('match_score', '—') }}</td></tr>
      {% endfor %}
    </tbody>
  </table>

  <h2>7. PEP Screening</h2>
  <p>PEP candidates identified: {{ screening.get('pep', []) | length }}</p>

  <h2>8. Adverse Information ({{ adverse.get('items', []) | length }})</h2>
  {% if adverse.get('items') %}
  <table>
    <thead><tr><th>Publisher</th><th>Classification</th><th>Nature</th><th>Entity</th><th>Passage</th></tr></thead>
    <tbody>
      {% for a in adverse.get('items', []) %}
      <tr><td>{{ a.get('publisher', '') }}</td><td>{{ a.get('classification', '') }}</td><td>{{ a.get('determination_nature', '') }}</td><td>{{ a.get('entity_discussed', '') }}</td><td>{{ a.get('relevant_passage', '') }}</td></tr>
      {% endfor %}
    </tbody>
  </table>
  {% endif %}

  <h2>9. Financial Position &amp; 10. Filing History</h2>
  <p>Accounts overdue: {{ financials.get('accounts_summary', {}).get('accounts_overdue', False) }} | Charges: {{ financials.get('charges_summary', {}).get('total', 0) }} (Outstanding: {{ financials.get('charges_summary', {}).get('outstanding', 0) }}) | Filings on record: {{ financials.get('filing_count', 0) }}</p>

  <h2>11. Risk Indicators &amp; Findings</h2>
  <table>
    <thead><tr><th>ID</th><th>Category</th><th>Severity</th><th>Title</th><th>Evidence Refs</th><th>Human Review Status</th></tr></thead>
    <tbody>
      {% for f in findings %}
      <tr>
        <td>{{ f.id }}</td><td>{{ f.category }}</td>
        <td><span class="badge sev-{{ f.severity }}">{{ f.severity }}</span></td>
        <td>{{ f.title }}</td>
        <td>{% for eid in f.evidence_ids %}<a class="ev-ref" href="#{{ eid }}">{{ eid }}</a>{% if not loop.last %}, {% endif %}{% endfor %}</td>
        <td>{{ f.review_status }}</td>
      </tr>
      {% endfor %}
    </tbody>
  </table>

  <h2>12. Unresolved Questions</h2>
  <ul>{% for q in unresolved_questions %}<li>{{ q }}</li>{% endfor %}</ul>

  <h2>13. Evidence Register</h2>
  <table>
    <thead><tr><th>Evidence ID</th><th>Claim Type</th><th>Value</th><th>Source</th><th>Method</th><th>Retrieved</th></tr></thead>
    <tbody>
      {% for ev in evidence %}
      <tr id="{{ ev.id }}">
        <td class="ev-ref">{{ ev.id }}</td><td>{{ ev.claim_type }}</td><td>{{ ev.claim_value }}</td>
        <td>{{ ev.source_organisation }}</td><td>{{ ev.extraction_method }}</td><td>{{ ev.retrieval_timestamp }}</td>
      </tr>
      {% endfor %}
    </tbody>
  </table>

  <h2>14. Human Reviewer Decisions &amp; Audit Trail ({{ audit_events | length }})</h2>
  <table>
    <thead><tr><th>Event</th><th>Actor</th><th>Role</th><th>Transition</th><th>Comments</th><th>Hash</th></tr></thead>
    <tbody>
      {% for a in audit_events %}
      <tr>
        <td>{{ a.get('event_type', '') }}</td><td>{{ a.get('actor_id', '') }}</td><td>{{ a.get('actor_role', '') }}</td>
        <td>{{ a.get('previous_status', '—') }} → {{ a.get('new_status', '—') }}</td>
        <td>{{ a.get('comments', '') }}</td><td class="ev-ref">{{ (a.get('event_hash', '') or '')[:12] }}</td>
      </tr>
      {% endfor %}
    </tbody>
  </table>

  <h2>15. Investigation Scope &amp; Limitations</h2>
  <p>Public data only. Absence of a record in searched datasets does not prove absence of risk or sanctions designation. Indirect economic interest calculations do not constitute proof of legal control.</p>
</body>
</html>
"""


def render_html_report(report_data: dict[str, Any]) -> str:
    """Render a self-contained HTML report with Jinja2 autoescaping."""
    env = Environment(autoescape=select_autoescape(["html", "xml"]))
    template = env.from_string(_HTML_TEMPLATE)
    return template.render(**report_data, generated_at=datetime.now(UTC).isoformat())


def render_pdf_report(report_data: dict[str, Any]) -> bytes:
    """Render a PDF report from the HTML template via WeasyPrint."""
    from weasyprint import HTML

    html_str = render_html_report(report_data)
    return HTML(string=html_str).write_pdf()


def render_json_report(report_data: dict[str, Any]) -> str:
    """Render a deterministic JSON export of the full investigation."""
    return json.dumps(report_data, indent=2, default=str)


def render_bods_export(report_data: dict[str, Any]) -> str:
    """Render a BODS v0.4 JSON export of entity, person, and relationship statements."""
    bods = (report_data.get("ownership") or {}).get("bods") or {}
    statements = [
        *list(bods.get("entities") or []),
        *list(bods.get("persons") or []),
        *list(bods.get("relationships") or []),
    ]
    payload = {
        "bodsVersion": "0.4",
        "publicationDetails": {
            "publicationDate": datetime.now(UTC).date().isoformat(),
            "publisher": {"name": "OpenCorp Intel Due Diligence Platform"},
        },
        "statements": statements,
    }
    return json.dumps(payload, indent=2, default=str)


def _neutralize_csv_cell(value: Any) -> Any:
    """Prevent spreadsheet formula injection on CSV cells."""
    if isinstance(value, str) and value and value[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{value}"
    return value


def render_csv_evidence_register(evidence_rows: list[dict[str, Any]]) -> str:
    """Render the evidence register as CSV."""
    buf = io.StringIO()
    fieldnames = [
        "id",
        "investigation_id",
        "subject_entity_id",
        "claim_type",
        "claim_value",
        "source_organisation",
        "source_url",
        "source_record_id",
        "retrieval_timestamp",
        "publication_date",
        "content_hash",
        "extraction_method",
        "verification_status",
    ]
    writer = csv.DictWriter(buf, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    for row in evidence_rows:
        safe_row = {k: _neutralize_csv_cell(v) for k, v in row.items()}
        writer.writerow(safe_row)
    return buf.getvalue()
