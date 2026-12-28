"""The n8n workflow that every student gets: one webhook that receives, one webhook that speaks."""
import re
import secrets
import unicodedata
import uuid

AI = "http://ai/v1"
INSTRUCTIONS = ("You are a friendly assistant. Your answers are read aloud, so answer like in a conversation: "
                "one or two short sentences, 25 words at most, no lists and no emoji. If you don't know something, say so.")


def slug(name: str) -> str:
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return (re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:16].strip("-") or "my") + "-" + secrets.token_hex(2)


def build(name: str, credential_id: str, credential_name: str) -> dict:
    path, cred = slug(name), {"openAiApi": {"id": credential_id, "name": credential_name}}

    def node(title, type_, version, x, y, params, **extra):
        return {"id": str(uuid.uuid4()), "name": title, "type": type_, "typeVersion": version,
                "position": [x, y], "parameters": params, **extra}

    def webhook(title, end, y):
        return node(title, "n8n-nodes-base.webhook", 2.2, 0, y, {
            "httpMethod": "POST", "path": f"{path}-{end}", "responseMode": "responseNode", "options": {}},
            webhookId=str(uuid.uuid4()))

    def note(title, x, y, w, h, color, text):
        return node(title, "n8n-nodes-base.stickyNote", 1, x, y, {"content": text, "width": w, "height": h, "color": color})

    http = {"method": "POST", "authentication": "predefinedCredentialType", "nodeCredentialType": "openAiApi", "sendBody": True}
    nodes = [
        note("Note 1", -60, -160, 1420, 620, 4,
             "## 1. Input webhook\nReceives your voice (`audio`) or typed text (`text`). Sends back `heard` and `reply`.\n\n"
             "**Your work:** open **Brain** and write who your assistant is in the **System Message**."),
        note("Note 2", -60, 500, 1420, 340, 5,
             "## 2. Output webhook\nReceives `text`. Sends back the spoken answer as a sound file.\n\n"
             "**Your work:** open **Mouth** to choose another voice and how fast it talks (`speed`, 0.7 to 1.5)."),
        webhook("Input webhook", "in", 60),
        node("Typed text?", "n8n-nodes-base.if", 2.2, 220, 60, {
            "conditions": {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose", "version": 2},
                           "combinator": "and", "conditions": [{
                               "id": "c1", "leftValue": "={{ $json.body.text }}", "rightValue": "",
                               "operator": {"type": "string", "operation": "notEmpty", "singleValue": True}}]},
            "looseTypeValidation": True, "options": {}}),
        node("Ears", "n8n-nodes-base.httpRequest", 4.5, 440, 160, {
            **http, "url": f"{AI}/audio/transcriptions", "contentType": "multipart-form-data",
            "bodyParameters": {"parameters": [{"parameterType": "formBinaryData", "name": "file", "inputDataFieldName": "audio"}]},
            "options": {"timeout": 120000}}, credentials=cred),
        node("Question", "n8n-nodes-base.set", 3.4, 660, 60, {
            "assignments": {"assignments": [
                {"id": "q1", "name": "question", "type": "string", "value": "={{ $json.text || $json.body?.text || '' }}"},
                {"id": "q3", "name": "plain", "type": "string",   # easy to compare: small letters, no commas
                 "value": "={{ ($json.text || $json.body?.text || '').toLowerCase().replace(/[^a-z0-9 ]/g, '') }}"},
                {"id": "q2", "name": "sessionId", "type": "string",
                 "value": "={{ $('Input webhook').first().json.body.sessionId || 'no-session' }}"}]}, "options": {}}),
        node("Brain", "@n8n/n8n-nodes-langchain.agent", 3.1, 880, 60, {
            "promptType": "define", "text": "={{ $json.question || 'I said nothing. Ask me to repeat.' }}",
            "options": {"systemMessage": INSTRUCTIONS}}),
        node("AI Model", "@n8n/n8n-nodes-langchain.lmChatOpenAi", 1.3, 860, 290, {
            "model": {"__rl": True, "mode": "id", "value": "voice-assistant-chat"}, "responsesApiEnabled": False,
            "options": {"temperature": 0.2, "maxTokens": 120, "timeout": 120000}}, credentials=cred),
        node("Send answer", "n8n-nodes-base.respondToWebhook", 1.5, 1200, 60, {
            "respondWith": "json", "options": {},
            "responseBody": "={{ JSON.stringify({ heard: $('Question').first().json.question, reply: $json.output }) }}"}),
        webhook("Output webhook", "out", 660),
        node("Mouth", "n8n-nodes-base.httpRequest", 4.5, 440, 660, {
            **http, "url": f"{AI}/audio/speech", "contentType": "json", "specifyBody": "keypair",
            "bodyParameters": {"parameters": [
                {"name": "input", "value": "={{ String($json.body.text || 'There is no text to read.').slice(0, 1500) }}"},
                {"name": "voice", "value": "warm-flame"},
                {"name": "speed", "value": "={{ 1.15 }}"}]},
            "options": {"timeout": 120000, "response": {"response": {"responseFormat": "file", "outputPropertyName": "data"}}}},
            credentials=cred),
        node("Send audio", "n8n-nodes-base.respondToWebhook", 1.5, 880, 660, {
            "respondWith": "binary", "responseDataSource": "set", "inputFieldName": "data", "options": {}}),
    ]
    to = lambda target, kind="main": {"node": target, "type": kind, "index": 0}
    connections = {
        "Input webhook": {"main": [[to("Typed text?")]]},
        "Typed text?": {"main": [[to("Question")], [to("Ears")]]},
        "Ears": {"main": [[to("Question")]]},
        "Question": {"main": [[to("Brain")]]},
        "Brain": {"main": [[to("Send answer")]]},
        "AI Model": {"ai_languageModel": [[to("Brain", "ai_languageModel")]]},
        "Output webhook": {"main": [[to("Mouth")]]},
        "Mouth": {"main": [[to("Send audio")]]},
    }
    return {"name": "My voice assistant", "nodes": nodes, "connections": connections, "settings": {"executionOrder": "v1"}}


def describe(workflow: dict) -> dict:
    """What the dashboard shows about a student's workflow, read from their real n8n workflow."""
    hooks = [n for n in workflow.get("nodes", []) if n["type"] == "n8n-nodes-base.webhook" and not n.get("disabled")]

    # By name. A renamed one is found because it is neither "input" nor "output".
    ins, outs = ([n for n in hooks if word in n["name"].lower()] for word in ("input", "output"))
    others = [n for n in hooks if n not in ins and n not in outs]
    ins = ins or [others.pop(0)] if ins or others else []
    outs = outs or others
    path = lambda found: found[0]["parameters"].get("path", "") if found else ""

    live = workflow.get("activeVersionId")
    return {"id": workflow["id"], "name": workflow["name"], "published": bool(live or workflow.get("active")),
            "unpublished_changes": bool(live and live != workflow.get("versionId")),
            "input": path(ins), "output": path(outs),
            # The student added a sleep mode when one of the answers can say "asleep"
            "sleep": any(re.search(r"\basleep\b", str(n["parameters"].get("responseBody", "")))
                         for n in workflow.get("nodes", []) if n["type"] == "n8n-nodes-base.respondToWebhook")}
