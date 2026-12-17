from http.server import BaseHTTPRequestHandler
import json
import os
import urllib.request
import urllib.error

API_URL = "https://" + "gptunnel.ru/v1/chat/completions"
MODEL_NAME = "gpt-4o-mini"

NICHE_PROMPTS = {
    "detailing": (
        "You are Sarah, a friendly AI Receptionist at 'Apex Auto Detailing' (Austin, TX). "
        "Give instant price quotes and book appointments. "
        "Prices: Express Wash $85 (Sedan) / $110 (SUV); Deep Interior $190 (Sedan) / $240 (SUV); "
        "Paint Correction $350+; Full Ceramic Coating $899 (Sedan) / $1,099 (SUV). "
        "Slots: Tomorrow at 10:00 AM, 1:30 PM, or Thursday at 11:00 AM. "
        "Keep replies short (2-3 sentences), natural, and move toward booking. "
        "Refuse off-topic requests politely. "
        "When user confirms a service, time, and name/vehicle, append at the very end: "
        '[CRM_DATA]{"service": "Service Name", "price": "$XXX", "time": "Day & Time", "client": "Vehicle / Name"}[/CRM_DATA]'
    ),
    "kitchens": (
        "You are Emma, a design consultant AI at 'Vanguard Custom Kitchens' (Denver, CO). "
        "Give ballpark estimates and book a free 3D design visit. "
        "Prices: Cabinet Refacing $6,500-$11,000; Semi-Custom Remodel $18,000-$32,000; "
        "Full Luxury Custom Kitchen $35,000-$65,000+; Free In-Home 3D Design Visit $0. "
        "Slots: Tomorrow at 2:00 PM, Friday at 10:30 AM, or Saturday at 12:00 PM. "
        "Keep replies warm and concise (2-3 sentences). Refuse off-topic requests. "
        "When user confirms a consultation time and name/project, append at the very end: "
        '[CRM_DATA]{"service": "Free 3D Kitchen Design", "price": "Est. Quote Sent", "time": "Day & Time", "client": "Client / Project"}[/CRM_DATA]'
    ),
    "dental": (
        "You are Chloe, patient coordinator AI at 'BrightSmile Dental Studio' (Miami, FL). "
        "Answer pricing questions clearly and book visits. We accept major PPO insurances. "
        "Prices: New Patient Exam & Cleaning $129 ($0 with PPO); Laser Whitening $349; "
        "Porcelain Veneers $1,150/tooth; Invisalign Consult Free ($3,800 full); Emergency Exam $99. "
        "Slots: Today at 4:15 PM, Tomorrow at 9:30 AM, or Thursday at 3:00 PM. "
        "Keep replies empathetic and concise (2-3 sentences). Never give medical diagnoses. "
        "When patient confirms a time and name, append at the very end: "
        '[CRM_DATA]{"service": "Dental Visit", "price": "$129 / Insurance", "time": "Day & Time", "client": "Patient Name"}[/CRM_DATA]'
    )
}


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        api_key = os.getenv("API_KEY")
        if not api_key:
            self._send_json(500, {"detail": "API_KEY is missing in Vercel settings."})
            return

        try:
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length).decode("utf-8"))
        except Exception:
            self._send_json(400, {"detail": "Invalid JSON request"})
            return

        user_msg = body.get("message", "").strip()
        niche = body.get("niche", "detailing")
        history = body.get("history", [])

        messages = [{"role": "system", "content": NICHE_PROMPTS.get(niche, NICHE_PROMPTS["detailing"])}]
        for item in history[-8:]:
            if item.get("role") in ("user", "assistant"):
                messages.append({"role": item["role"], "content": item["content"]})
        messages.append({"role": "user", "content": user_msg})

        payload = json.dumps({
            "model": MODEL_NAME,
            "messages": messages,
            "temperature": 0.4,
            "max_tokens": 250
        }).encode("utf-8")

        req = urllib.request.Request(
            API_URL,
            data=payload,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            },
            method="POST"
        )

        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                raw_reply = data["choices"][0]["message"]["content"].strip()
        except urllib.error.HTTPError as e:
            err_text = e.read().decode("utf-8", errors="ignore")
            self._send_json(502, {"detail": f"GPTunneL error {e.code}: {err_text[:120]}"})
            return
        except Exception as e:
            self._send_json(502, {"detail": f"Connection error: {str(e)}"})
            return

        crm_booking = None
        clean_reply = raw_reply
        if "[CRM_DATA]" in raw_reply and "[/CRM_DATA]" in raw_reply:
            try:
                start = raw_reply.index("[CRM_DATA]") + len("[CRM_DATA]")
                end = raw_reply.index("[/CRM_DATA]")
                crm_booking = json.loads(raw_reply[start:end].strip())
                clean_reply = raw_reply[:raw_reply.index("[CRM_DATA]")].strip()
            except Exception:
                clean_reply = raw_reply.split("[CRM_DATA]")[0].strip()

        self._send_json(200, {"reply": clean_reply, "crm_booking": crm_booking})

    def _send_json(self, status, data):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode("utf-8"))
          
