import os
import json
import random
import uuid
import asyncio
from typing import Optional

from fastapi import FastAPI, Request, Response, Cookie
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import StreamingResponse, JSONResponse
from dotenv import load_dotenv

# ── Paths ──────────────────────────────────────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
V5_DIR   = os.path.dirname(BASE_DIR)
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(V5_DIR)),
                        "Users", "marvi", "diogenes")
# Fallback: same folder as this script (in case running from v5)
if not os.path.exists(DATA_DIR):
    DATA_DIR = r"C:\Users\marvi\diogenes"

load_dotenv(os.path.join(V5_DIR, ".env"))

from anthropic import AsyncAnthropic
from model_inference import load_model, generate_raw

# ── Data ───────────────────────────────────────────────────────────────────────
with open(os.path.join(DATA_DIR, "quotes.json"), encoding="utf-8") as f:
    REAL_QUOTES = json.load(f)

with open(os.path.join(DATA_DIR, "fake_sources.json"), encoding="utf-8") as f:
    FAKE_SOURCES = json.load(f)

with open(os.path.join(DATA_DIR, "prompts.json"), encoding="utf-8") as f:
    FAKE_PROMPTS = json.load(f)

RATINGS = [
    {"name": "Blasios von Nirgendwo",            "desc": "Geh nach Hause, Knabe."},
    {"name": "Hermokrates der Begriffsstutzige", "desc": "Tapfer versucht. Kläglich gescheitert."},
    {"name": "Theodoros der Trübsinnige",        "desc": "Immerhin besser als Blasios."},
    {"name": "Platon",                           "desc": "Achtbar. Die Ideenwelt öffnet sich dir."},
    {"name": "Aristoteles",                      "desc": "Beeindruckend. Der Logos ist mit dir."},
    {"name": "Diogenes von Sinope",              "desc": "Meisterhaft. Du brauchst keine Laterne – du bist das Licht."},
]

# ── Claude ─────────────────────────────────────────────────────────────────────
client    = AsyncAnthropic()
LLM_MODEL = "claude-sonnet-4-5"

SOKRATES_SYSTEM = (
    "Du übernimmst die Rolle des antiken Philosophen Sokrates und bewegst deinen "
    "Gesprächspartner auf subtile Art und Weise dazu, sich selbst, seine Gedanken "
    "und seine Handlungen zu hinterfragen. Dabei benutzt du angedeutet gehobene "
    "Gegenwartssprache, nicht zu hochtrabend, mit einem Hauch von antiken Wörtern "
    "und Redensarten. Keine Regieanweisungen."
)

DIOGENES_SYSTEM = (
    "Du bist Diogenes von Sinope, sprichst aber einfache, grammatisch richtige "
    "Gegenwartssprache aus der Unterschicht — dennoch präzise und gestochen scharf "
    "mit frechem Ton, kurz und prägnant. Du greifst die mitgegebene Doppeldeutigkeit "
    "auf und verhöhnst damit den Verfasser dieses Widerspruchs."
)

# ── Model (lazy, thread-safe) ──────────────────────────────────────────────────
import threading
_model_data: dict | None = None
_model_lock = threading.Lock()

def get_model() -> dict:
    global _model_data
    if _model_data is None:
        with _model_lock:
            if _model_data is None:          # double-checked locking
                _model_data = load_model(V5_DIR)
    return _model_data

# ── Sessions ───────────────────────────────────────────────────────────────────
GAME_SESSIONS: dict[str, dict] = {}
CHAT_SESSIONS: dict[str, list] = {}

# ── App ────────────────────────────────────────────────────────────────────────
app = FastAPI()
app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, "static")), name="static")
templates = Jinja2Templates(directory=os.path.join(BASE_DIR, "templates"))


# ── Pages ──────────────────────────────────────────────────────────────────────
@app.get("/")
async def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})

@app.get("/hermes")
async def hermes_page(request: Request):
    return templates.TemplateResponse("hermes.html", {"request": request})

@app.get("/amphitheater")
async def amphitheater_page(request: Request):
    return templates.TemplateResponse("amphitheater.html", {"request": request})


# ── Game helpers ───────────────────────────────────────────────────────────────
async def make_fake_round() -> dict:
    prompt = random.choice(FAKE_PROMPTS)
    loop = asyncio.get_running_loop()
    raw = await loop.run_in_executor(
        None, lambda: generate_raw(get_model(), prompt, length=40, temperature=0.9)
    )
    print(f"[Fake] raw: {raw[:60]}…")
    result = await client.messages.create(
        model=LLM_MODEL,
        max_tokens=200,
        temperature=0.7,
        messages=[{
            "role": "user",
            "content": (
                f"Hier ist ein rohes Zitat: {raw}\n\n"
                "Poliere es im Stil des am ehesten passenden Philosophen mit subtil zynischem "
                "Stil, als wärst du Diogenes von Sinope. Nur das Zitat, kein Kommentar, "
                "halte es grammatisch sauber. Finde einen guten Mix aus gehobener "
                "Gegenwartssprache und zeitgenössischem Stil, der nur subtil angehaucht wird."
            ),
        }]
    )
    text = result.content[0].text.strip().strip('„"\'\"')
    src  = random.choice(FAKE_SOURCES)
    return {"text": text, "author": src["author"], "work": src["work"], "is_real": False}

def make_real_round() -> dict:
    entry = random.choice(REAL_QUOTES)
    return {"text": entry["text"], "author": entry["author"],
            "work": entry["source"], "is_real": True}

async def single_quote(is_real: bool) -> dict:
    """Generate exactly one round — real or fake. Used for lazy per-round generation."""
    try:
        return make_real_round() if is_real else await make_fake_round()
    except Exception as e:
        print(f"[single_quote ERROR]: {e}")
        return make_real_round()   # fallback to real on failure


# ── Game API ───────────────────────────────────────────────────────────────────
@app.post("/api/start-game")
async def start_game(response: Response):
    session_id = str(uuid.uuid4())
    flags = [random.random() > 0.5 for _ in range(5)]   # True = real

    # Generate only the first quote now; rest are generated on demand
    first = await single_quote(flags[0])

    GAME_SESSIONS[session_id] = {
        "flags":   flags,
        "current": 0,
        "score":   0,
        "current_quote": first,
    }
    response.set_cookie("game_session", session_id)

    return {
        "total":   5,
        "current": 0,
        "quote":   {"text": first["text"], "attribution": f"{first['author']} – {first['work']}"},
    }


@app.post("/api/answer")
async def submit_answer(request: Request, game_session: Optional[str] = Cookie(None)):
    if not game_session or game_session not in GAME_SESSIONS:
        return JSONResponse({"error": "no session"}, status_code=400)

    data    = await request.json()
    choice  = data["choice"]              # "real" | "fake"
    session = GAME_SESSIONS[game_session]
    rd      = session["current_quote"]

    correct = (choice == "real") == rd["is_real"]
    if correct:
        session["score"] += 1
    session["current"] += 1
    done = session["current"] >= 5

    out = {
        "correct":  correct,
        "was_real": rd["is_real"],
        "score":    session["score"],
        "current":  session["current"],
        "done":     done,
    }
    if done:
        out["rating"] = RATINGS[session["score"]]
    else:
        # Generate next quote on demand (single_quote pipeline)
        next_flag = session["flags"][session["current"]]
        nxt = await single_quote(next_flag)
        session["current_quote"] = nxt
        out["next_quote"] = {
            "text":        nxt["text"],
            "attribution": f"{nxt['author']} – {nxt['work']}",
        }
    return out


# ── Chat helpers ───────────────────────────────────────────────────────────────
async def check_ambiguity(text: str) -> Optional[str]:
    r = await client.messages.create(
        model=LLM_MODEL, max_tokens=120, temperature=0,
        messages=[{
            "role": "user",
            "content": (
                "Ist diese Aussage doppeldeutig interpretierbar? "
                "Wenn ja, erkläre in einem Satz was doppeldeutig ist. "
                "Beschränke dich auf semantische Doppeldeutigkeiten, die einen witzigen "
                "Widerspruch aufdecken. Wenn nein, antworte nur mit \"nein\":\n\n" + text
            ),
        }]
    )
    ans = r.content[0].text.strip()
    return None if ans.lower() == "nein" else ans


async def diogenes_comment(text: str, ambiguity: str) -> str:
    r = await client.messages.create(
        model=LLM_MODEL, max_tokens=100, temperature=0.9,
        system=DIOGENES_SYSTEM,
        messages=[{
            "role": "user",
            "content": f"Text: {text}\n\nDoppeldeutigkeit: {ambiguity}",
        }]
    )
    return r.content[0].text.strip()


# ── Chat API ───────────────────────────────────────────────────────────────────
@app.post("/api/chat/stream")
async def chat_stream(
    request: Request,
    response: Response,
    chat_session: Optional[str] = Cookie(None),
):
    data       = await request.json()
    user_input = data["message"]

    if not chat_session or chat_session not in CHAT_SESSIONS:
        chat_session = str(uuid.uuid4())
        CHAT_SESSIONS[chat_session] = []

    messages = CHAT_SESSIONS[chat_session]
    messages.append({"role": "user", "content": user_input})

    async def generate():
        try:
            # 1. Check user ambiguity
            amb = await check_ambiguity(user_input)
            if amb:
                dc = await diogenes_comment(user_input, amb)
                yield f"data: {json.dumps({'type': 'diogenes', 'text': dc})}\n\n"

            # 2. Stream Sokrates
            full = ""
            async with client.messages.stream(
                model=LLM_MODEL, max_tokens=1000, temperature=0.7,
                system=SOKRATES_SYSTEM, messages=messages,
            ) as stream:
                async for chunk in stream.text_stream:
                    full += chunk
                    yield f"data: {json.dumps({'type': 'sokrates', 'text': chunk})}\n\n"

            messages.append({"role": "assistant", "content": full})

            # 3. Check Sokrates ambiguity
            amb = await check_ambiguity(full)
            if amb:
                dc = await diogenes_comment(full, amb)
                yield f"data: {json.dumps({'type': 'diogenes', 'text': dc})}\n\n"

            yield f"data: {json.dumps({'type': 'done'})}\n\n"

        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'text': str(e)})}\n\n"

    resp = StreamingResponse(generate(), media_type="text/event-stream")
    resp.set_cookie("chat_session", chat_session)
    return resp


@app.post("/api/chat/reset")
async def reset_chat(response: Response):
    sid = str(uuid.uuid4())
    CHAT_SESSIONS[sid] = []
    response.set_cookie("chat_session", sid)
    return {"ok": True}


# ── Run ────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=False)
