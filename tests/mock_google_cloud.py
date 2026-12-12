"""Stateful local HTTP harness emulating Google Cloud OAuth 2.0 & Workspace/Maps REST APIs.

Used strictly in automated pytest and Playwright E2E suites so zero fake data ever lives
in production ``app/`` code while full HTTP OAuth PKCE, token refresh, and CRUD are verified.
"""
from __future__ import annotations

import json
import threading
import urllib.parse
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


class MockGoogleCloudState:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        now = datetime.now(UTC)
        self.events: dict[str, dict[str, Any]] = {
            "ev-live-1": {
                "id": "ev-live-1",
                "summary": "Live Series A Architecture Review",
                "location": "SoMa Tech Center, San Francisco",
                "description": "Live synced from Google Calendar API v3",
                "start": {"dateTime": (now + timedelta(minutes=40)).isoformat(timespec="seconds")},
                "end": {"dateTime": (now + timedelta(minutes=85)).isoformat(timespec="seconds")},
                "attendees": [{"email": "maya@sequoia.example"}],
                "htmlLink": "https://calendar.google.com/calendar/event?eid=ev-live-1",
            }
        }
        self.messages: dict[str, dict[str, Any]] = {
            "msg-live-1": {
                "id": "msg-live-1",
                "threadId": "th-1",
                "labelIds": ["INBOX", "IMPORTANT", "UNREAD"],
                "snippet": "Please approve the production rollout checklist before Friday.",
                "payload": {
                    "headers": [
                        {"name": "Subject", "value": "Action Required: Production Rollout Signoff"},
                        {"name": "From", "value": "maya@sequoia.example"},
                        {"name": "Date", "value": now.isoformat(timespec="seconds")},
                    ]
                },
            }
        }
        self.files: dict[str, dict[str, Any]] = {
            "doc-live-1": {
                "id": "doc-live-1",
                "name": "OMNIS Live Engineering Roadmap",
                "mimeType": "application/vnd.google-apps.document",
                "webViewLink": "https://docs.google.com/document/d/doc-live-1/edit",
                "modifiedTime": now.isoformat(timespec="seconds"),
                "content": "Initial roadmap content.\n",
            }
        }
        self.tasks: dict[str, dict[str, Any]] = {
            "task-live-1": {
                "id": "task-live-1",
                "title": "Review Q4 Cloud Security Audit",
                "notes": "Synced from live Google Tasks API",
                "status": "needsAction",
            }
        }
        self.sheets_meta: dict[str, dict[str, Any]] = {}
        self.forms_meta: dict[str, dict[str, Any]] = {}
        self.forms_responses: dict[str, list[dict[str, Any]]] = {}
        self.contacts: list[dict[str, Any]] = []
        self.drafts: list[dict[str, Any]] = []
        self.revoked_tokens: list[str] = []
        self.active_userinfo: dict[str, str] = {
            "email": "founder@omnis-live.io",
            "name": "OMNIS Founder",
            "picture": "https://lh3.googleusercontent.com/a/default-user",
        }
        self._seq = 10

    def next_id(self, prefix: str) -> str:
        self._seq += 1
        return f"{prefix}-{self._seq}"


def start_mock_google_server() -> tuple[ThreadingHTTPServer, str, MockGoogleCloudState]:
    state = MockGoogleCloudState()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            return

        def _json(self, code: int, payload: Any) -> None:
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _body_bytes(self) -> bytes:
            length = int(self.headers.get("Content-Length") or 0)
            return self.rfile.read(length) if length > 0 else b""

        def _body_json(self) -> dict[str, Any]:
            raw = self._body_bytes()
            return json.loads(raw.decode("utf-8")) if raw else {}

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)

            if path == "/token":
                self._json(405, {"error": "method_not_allowed"})
                return
            if path == "/oauth2/v2/userinfo":
                self._json(200, state.active_userinfo)
                return
            if path.startswith("/v4/spreadsheets/"):
                sid = urllib.parse.unquote(path.rsplit("/", 1)[-1])
                meta = state.sheets_meta.get(sid) or {
                    "properties": {"title": "Sheet"},
                    "sheets": [{"properties": {"title": "KPIs", "gridProperties": {"rowCount": 120, "columnCount": 8}}}],
                }
                self._json(200, meta)
                return
            if path.startswith("/v1/forms/") and path.endswith("/responses"):
                fid = urllib.parse.unquote(path.split("/v1/forms/")[1].split("/responses")[0])
                self._json(200, {"responses": state.forms_responses.get(fid, [])})
                return
            if path.startswith("/v1/forms/"):
                fid = urllib.parse.unquote(path.rsplit("/", 1)[-1])
                meta = state.forms_meta.get(fid) or {
                    "formId": fid,
                    "info": {"title": "Feedback Form", "description": "Collect user feedback"},
                    "items": [{"itemId": "q1"}, {"itemId": "q2"}, {"itemId": "q3"}],
                }
                self._json(200, meta)
                return
            if path == "/v1/people/me/connections":
                self._json(200, {"connections": state.contacts})
                return
            if path == "/calendar/v3/calendars/primary/events":
                self._json(200, {"items": list(state.events.values())})
                return
            if path == "/gmail/v1/users/me/messages":
                inbox = [
                    {"id": m["id"], "threadId": m["threadId"]}
                    for m in state.messages.values()
                    if "INBOX" in m.get("labelIds", [])
                ]
                self._json(200, {"messages": inbox})
                return
            if path.startswith("/gmail/v1/users/me/messages/"):
                mid = urllib.parse.unquote(path.rsplit("/", 1)[-1])
                msg = state.messages.get(mid)
                if not msg:
                    self._json(404, {"error": "not_found"})
                    return
                self._json(200, msg)
                return
            if path == "/drive/v3/files":
                self._json(200, {"files": list(state.files.values())})
                return
            if path == "/tasks/v1/lists/@default/tasks":
                self._json(200, {"items": list(state.tasks.values())})
                return
            if path == "/maps/api/directions/json":
                orig = qs.get("origin", ["Home"])[0]
                dest = qs.get("destination", ["Office"])[0]
                self._json(200, {
                    "status": "OK",
                    "routes": [{
                        "summary": "US-101 N",
                        "legs": [{
                            "start_address": orig,
                            "end_address": dest,
                            "distance": {"value": 18400},
                            "duration": {"value": 1320},
                            "duration_in_traffic": {"value": 2100},
                        }],
                    }],
                })
                return
            self._json(404, {"error": f"unhandled GET {path}"})

        def do_POST(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            if path == "/token":
                raw = self._body_bytes().decode("utf-8")
                form = urllib.parse.parse_qs(raw)
                grant = form.get("grant_type", [""])[0]
                if grant == "refresh_token":
                    self._json(200, {
                        "access_token": "ya29.refreshed_live_token_9999",
                        "expires_in": 3600,
                        "token_type": "Bearer",
                    })
                else:
                    self._json(200, {
                        "access_token": "ya29.live_oauth_token_12345",
                        "refresh_token": "1//0glive_refresh_token_67890",
                        "expires_in": 3600,
                        "token_type": "Bearer",
                    })
                return
            if path == "/revoke":
                qs = urllib.parse.parse_qs(parsed.query)
                tok = qs.get("token", [""])[0]
                if tok:
                    state.revoked_tokens.append(tok)
                self._json(200, {"revoked": True})
                return
            if path == "/gmail/v1/users/me/drafts":
                body = self._body_json()
                did = state.next_id("draft-live")
                entry = {"id": did, "message": body.get("message", {})}
                state.drafts.append(entry)
                self._json(200, entry)
                return
            if path == "/calendar/v3/calendars/primary/events":
                body = self._body_json()
                eid = state.next_id("ev-live")
                ev = {
                    "id": eid,
                    "summary": body.get("summary", "Untitled"),
                    "location": body.get("location", ""),
                    "description": body.get("description", ""),
                    "start": body.get("start", {}),
                    "end": body.get("end", {}),
                    "attendees": body.get("attendees", []),
                    "htmlLink": f"https://calendar.google.com/calendar/event?eid={eid}",
                }
                state.events[eid] = ev
                self._json(200, ev)
                return
            if path == "/gmail/v1/users/me/messages/send":
                mid = state.next_id("msg-sent")
                self._json(200, {"id": mid, "threadId": f"th-{mid}", "labelIds": ["SENT"]})
                return
            if path.endswith("/modify") and "/gmail/v1/users/me/messages/" in path:
                mid = urllib.parse.unquote(path.split("/messages/")[1].split("/modify")[0])
                body = self._body_json()
                msg = state.messages.get(mid)
                if not msg:
                    self._json(404, {"error": "not_found"})
                    return
                rem = set(body.get("removeLabelIds", []))
                msg["labelIds"] = [lbl for lbl in msg.get("labelIds", []) if lbl not in rem]
                self._json(200, msg)
                return
            if path == "/v1/documents":
                body = self._body_json()
                did = state.next_id("doc-live")
                doc_entry = {
                    "id": did,
                    "name": body.get("title", "Untitled Doc"),
                    "mimeType": "application/vnd.google-apps.document",
                    "webViewLink": f"https://docs.google.com/document/d/{did}/edit",
                    "modifiedTime": datetime.now(UTC).isoformat(timespec="seconds"),
                    "content": "",
                }
                state.files[did] = doc_entry
                self._json(200, {"documentId": did, "title": doc_entry["name"]})
                return
            if path.startswith("/v1/documents/") and path.endswith(":batchUpdate"):
                did = urllib.parse.unquote(path.split("/v1/documents/")[1].split(":batchUpdate")[0])
                body = self._body_json()
                doc = state.files.get(did)
                if doc:
                    for req in body.get("requests", []):
                        ins = req.get("insertText", {}).get("text", "")
                        doc["content"] = ins + doc.get("content", "")
                self._json(200, {"documentId": did, "replies": [{}]})
                return
            if path == "/tasks/v1/lists/@default/tasks":
                body = self._body_json()
                tid = state.next_id("task-live")
                task = {
                    "id": tid,
                    "title": body.get("title", "Task"),
                    "notes": body.get("notes", ""),
                    "status": "needsAction",
                }
                state.tasks[tid] = task
                self._json(200, task)
                return
            if path == "/v1/places:searchText":
                body = self._body_json()
                q = body.get("textQuery", "Place")
                self._json(200, {
                    "places": [{
                        "id": "place-1",
                        "displayName": {"text": f"Blue Bottle — {q[:28]}"},
                        "formattedAddress": "66 Mint St, San Francisco, CA",
                        "rating": 4.8,
                        "googleMapsUri": "https://maps.google.com/?cid=1",
                    }],
                })
                return
            self._json(404, {"error": f"unhandled POST {path}"})

        def do_PATCH(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            body = self._body_json()

            if path.startswith("/calendar/v3/calendars/primary/events/"):
                eid = urllib.parse.unquote(path.rsplit("/", 1)[-1])
                ev = state.events.get(eid)
                if not ev:
                    self._json(404, {"error": "not_found"})
                    return
                for k in ("summary", "location", "description", "start", "end"):
                    if k in body and body[k] is not None:
                        ev[k] = body[k]
                self._json(200, ev)
                return
            if path.startswith("/drive/v3/files/"):
                fid = urllib.parse.unquote(path.rsplit("/", 1)[-1])
                f = state.files.get(fid)
                if not f:
                    self._json(404, {"error": "not_found"})
                    return
                if "name" in body:
                    f["name"] = body["name"]
                self._json(200, f)
                return
            if path.startswith("/tasks/v1/lists/@default/tasks/"):
                tid = urllib.parse.unquote(path.rsplit("/", 1)[-1])
                t = state.tasks.get(tid)
                if not t:
                    self._json(404, {"error": "not_found"})
                    return
                for k in ("title", "notes", "status"):
                    if k in body and body[k] is not None:
                        t[k] = body[k]
                self._json(200, t)
                return
            self._json(404, {"error": f"unhandled PATCH {path}"})

        def do_DELETE(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            if path.startswith("/calendar/v3/calendars/primary/events/"):
                eid = urllib.parse.unquote(path.rsplit("/", 1)[-1])
                state.events.pop(eid, None)
                self.send_response(204)
                self.end_headers()
                return
            if path.startswith("/tasks/v1/lists/@default/tasks/"):
                tid = urllib.parse.unquote(path.rsplit("/", 1)[-1])
                state.tasks.pop(tid, None)
                self.send_response(204)
                self.end_headers()
                return
            self._json(404, {"error": f"unhandled DELETE {path}"})

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{port}", state
