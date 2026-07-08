import asyncio
import base64
import json
import os
import uuid
from typing import Any, Dict, Optional, Tuple

import httpx
import uvicorn
import websockets
from dotenv import load_dotenv
from fastapi import Body, FastAPI, WebSocket, WebSocketDisconnect, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from config import config
from db import (
    append_transcript,
    close_db,
    init_db,
    log_call_start,
    mark_call_end,
    update_call_classification,
)
from log_utils import get_transcript_logger, handle_log_uploads
from powder_functions import FUNCTION_MAP
from business_logic import classify_conversation_transcript
from claim_vetting import validate_claim

class ClaimRequest(BaseModel):
    age: Optional[int] = None
    gender: Optional[str] = None
    diagnosis: Optional[str] = None
    procedure: Optional[str] = None
    drugs: Optional[str] = None
    specialty: Optional[str] = None
    lab: Optional[str] = None


load_dotenv()


# Set up transcript file logging using utility
transcript_logger = get_transcript_logger("transcript.log")
_transcript_cache: Dict[Tuple[str, str], str] = {}
_call_contexts: Dict[str, Dict[str, Any]] = {}

app = FastAPI()


@app.on_event("startup")
async def startup_event():
    await init_db()


@app.on_event("shutdown")
async def shutdown_event():
    await close_db()

# Health check endpoint
@app.api_route("/", methods=["GET", "HEAD"])
@app.api_route("/healthz", methods=["GET", "HEAD"])
async def health():
    return {"status": "ok"}


@app.api_route("/incoming-call", methods=["GET", "POST"])
async def handle_incoming_call(request: Request):
    """
    Returns the TeXML/TwiML required to connect the active phone call 
    to our WebSocket endpoint.
    """
    # Build the WebSocket URL dynamically based on the incoming request
    host = request.headers.get("host", request.url.hostname)
    scheme = "wss" if request.headers.get("x-forwarded-proto", request.url.scheme) == "https" else "ws"
    ws_url = f"{scheme}://{host}/twilio"
    
    xml_data = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Connect>
        <Stream url="{ws_url}" />
    </Connect>
</Response>"""
    
    return HTMLResponse(content=xml_data, media_type="application/xml")




@app.post("/vet-claim")
async def vet_claim(claim: ClaimRequest):
    """
    Endpoint to vet a medical claim.
    Accepts JSON with optional fields: age, gender, diagnosis, procedure, drugs, specialty, lab.
    """
    result = validate_claim(claim.model_dump(exclude_none=False))
    return {"result": result}


def sts_connect():
    api_key = os.getenv("DEEPGRAM_API_KEY")
    if not api_key:
        raise Exception("DEEPGRAM_API_KEY not found")

    sts_ws = websockets.connect(
        "wss://agent.deepgram.com/v1/agent/converse",
        subprotocols=["token", api_key]
    )
    return sts_ws



def sts_connect():
    api_key = os.getenv("DEEPGRAM_API_KEY")
    if not api_key:
        raise Exception("DEEPGRAM_API_KEY not found")

    sts_ws = websockets.connect(
        "wss://agent.deepgram.com/v1/agent/converse",
        subprotocols=["token", api_key]
    )
    return sts_ws


# def load_config():
#     with open("config.json", "r") as f:
#         return json.load(f)


async def handle_barge_in(decoded, twilio_ws, streamsid):
    if decoded.get("type") == "UserStartedSpeaking":
        clear_message = {
            "event": "clear",
            "streamSid": streamsid
        }
        await twilio_ws.send_text(json.dumps(clear_message))
        print("Sent clear event to Telnyx")


async def execute_function_call(func_name, arguments):
    if func_name in FUNCTION_MAP:
        result = await FUNCTION_MAP[func_name](arguments)
        transcript_logger.info(f"Function call result: {result}")
        return result
    else:
        result = {"error": f"Unknown function: {func_name}"}
        transcript_logger.error(f"Error: Unknown function {func_name}")
        return result


def create_function_call_response(func_id, func_name, result):
    return {
        "type": "FunctionCallResponse",
        "id": func_id,
        "name": func_name,
        "content": json.dumps(result)
    }


async def handle_function_call_request(decoded, sts_ws, streamsid):
    try:
        for function_call in decoded["functions"]:
            func_name = function_call["name"]
            func_id = function_call["id"]
            arguments = json.loads(function_call["arguments"])

            transcript_logger.info(f"Function call: {func_name} (ID: {func_id}), arguments: {arguments}")

            result = await execute_function_call(func_name, arguments)
            if func_name == "end_call":
                call_control_id = get_call_control_id_for_stream(streamsid)
                await trigger_telnyx_hangup(call_control_id)

            function_result = create_function_call_response(func_id, func_name, result)
            await sts_ws.send(json.dumps(function_result))
            print(f"Sent function result: {function_result}")

    except Exception as e:
        transcript_logger.error(f"Error calling function: {e}")
        error_result = create_function_call_response(
            func_id if "func_id" in locals() else "unknown",
            func_name if "func_name" in locals() else "unknown",
            {"error": f"Function call failed with: {str(e)}"}
        )
        await sts_ws.send(json.dumps(error_result))


def extract_transcript_text(message):
    """Attempts to normalize Deepgram content payloads into a plain string."""
    content = message.get("content")
    if isinstance(content, list):
        parts = []
        for chunk in content:
            if isinstance(chunk, dict):
                text = chunk.get("text") or chunk.get("value")
                if isinstance(text, str):
                    parts.append(text.strip())
                elif text is not None:
                    parts.append(str(text).strip())
            elif isinstance(chunk, str):
                parts.append(chunk.strip())
        return " ".join(part for part in parts if part)
    if isinstance(content, str):
        return content.strip()
    if content is not None:
        return str(content).strip()
    return ""


def set_call_context(stream_id: Optional[str], context: Dict[str, Any]) -> None:
    if not stream_id:
        return
    _call_contexts[stream_id] = context


def get_call_context(stream_id: Optional[str]) -> Dict[str, Any]:
    if not stream_id:
        return {}
    return _call_contexts.get(stream_id, {})


def clear_call_context(stream_id: Optional[str]) -> None:
    if not stream_id:
        return
    _call_contexts.pop(stream_id, None)


def get_call_control_id_for_stream(stream_id: Optional[str]) -> Optional[str]:
    context = get_call_context(stream_id)
    return context.get("call_control_id") if context else None


async def handle_text_message(decoded, twilio_ws, sts_ws, streamsid):
    await handle_barge_in(decoded, twilio_ws, streamsid)

    if decoded.get("type") == "FunctionCallRequest":
        await handle_function_call_request(decoded, sts_ws, streamsid)


async def sts_sender(sts_ws, audio_queue):
    print("sts_sender started")
    while True:
        chunk = await audio_queue.get()
        await sts_ws.send(chunk)


async def sts_receiver(sts_ws, twilio_ws, call_context_queue):
    print("sts_receiver started")
    call_context = await call_context_queue.get()
    streamsid = call_context.get("stream_id") if isinstance(call_context, dict) else None
    call_control_id = call_context.get("call_control_id") if isinstance(call_context, dict) else None

    async for message in sts_ws:
        if type(message) is str:
            decoded = json.loads(message)
            # Log transcript if present
            try:
                # Deepgram typically uses 'transcript' or 'text' for recognized speech
                # transcript = decoded.get("transcript") or decoded.get("text")
                # if transcript:
                if "content" in decoded and "role" in decoded:
                    transcript_text = extract_transcript_text(decoded)
                    role = decoded.get('role')
                    if transcript_text and should_log_transcript(call_control_id, role, transcript_text):
                        transcript_logger.info(f"{role}: {transcript_text}")
                        await append_transcript(call_control_id, f"{role}: {transcript_text}")
                        call_context.setdefault("transcript_lines", []).append(f"{role}: {transcript_text}")
                else:
                    print(decoded)
            except Exception:
                pass
            await handle_text_message(decoded, twilio_ws, sts_ws, streamsid)
            continue

        raw_mulaw = message

        CHUNK_SIZE = 160
        for i in range(0, len(raw_mulaw), CHUNK_SIZE):
            chunk = raw_mulaw[i:i+CHUNK_SIZE]
            media_message = {
                "event": "media",
                "streamSid": streamsid,
                "media": {"payload": base64.b64encode(chunk).decode("ascii")}
            }
            await twilio_ws.send_text(json.dumps(media_message))
            
        # Log that we are sending audio back to the caller
        if len(raw_mulaw) > 0:
            print(f"Sent {len(raw_mulaw)} bytes of audio to Telnyx (in {CHUNK_SIZE}-byte chunks)")


async def twilio_receiver(twilio_ws, audio_queue, call_context_queue):
    BUFFER_SIZE = 20 * 160
    inbuffer = bytearray(b"")
    call_context = None
    streamsid = None

    while True:
        try:
            message = await twilio_ws.receive_text()
            data = json.loads(message)
            event = data["event"]

            if event == "start":
                print(f"\n\nStart Event: {data}")
                streamsid = data.get("stream_id")
                call_context = {
                    "stream_id": streamsid,
                    "call_control_id": data.get("start", {}).get("call_control_id"),
                    "transcript_lines": [],
                }
                set_call_context(streamsid, call_context)
                call_context_queue.put_nowait(call_context)
                await log_call_start(data.get("start", {}), streamsid)
            elif event == "connected":
                print(f"\n\nConnected Event: {data}")
                continue
            elif event == "media":
                media = data["media"]
                chunk = base64.b64decode(media["payload"])
                if media["track"] == "inbound":
                    inbuffer.extend(chunk)
            elif event == "stop":
                print(f"\n\nStop event: {data}")
                print("++++++++++++++++++++++")
                call_control_id = data.get("stop", {}).get("call_control_id")
                print(f"Control id: {call_control_id}")
                await mark_call_end(call_control_id)
                print("Call Ended")
                clear_transcript_cache(call_control_id)
                print("Transcript cache cleared")
                transcript_lines = (call_context or {}).get("transcript_lines", [])
                transcript_text = "\n".join(transcript_lines)
                print(f"Transcript Text: {transcript_text}")
                classification = await classify_conversation_transcript(transcript_text)
                print(f"Conversation classification: {classification}")
                try:
                    await update_call_classification(call_control_id, classification)
                except Exception as exc:
                    print(f"Failed to persist conversation classification: {exc}")
                clear_call_context(streamsid)
                break

            while len(inbuffer) >= BUFFER_SIZE:
                chunk = inbuffer[:BUFFER_SIZE]
                audio_queue.put_nowait(chunk)
                inbuffer = inbuffer[BUFFER_SIZE:]
        except WebSocketDisconnect as e:
            print(f"Telnyx WebSocket Disconnected: {e}")
            break
        except Exception as e:
            print(f"Error in Telnyx receiver: {e}")
            break



# FastAPI WebSocket endpoint
@app.websocket("/twilio")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    audio_queue = asyncio.Queue()
    call_context_queue = asyncio.Queue()

    async with sts_connect() as sts_ws:
        config_message = config
        await sts_ws.send(json.dumps(config_message))

        # Run the three coroutines concurrently
        sender_task = asyncio.create_task(sts_sender(sts_ws, audio_queue))
        receiver_task = asyncio.create_task(sts_receiver(sts_ws, websocket, call_context_queue))
        twilio_task = asyncio.create_task(twilio_receiver(websocket, audio_queue, call_context_queue))

        done, pending = await asyncio.wait(
            [sender_task, receiver_task, twilio_task],
            return_when=asyncio.FIRST_COMPLETED
        )
        for task in done:
            try:
                task.result()
            except Exception as e:
                print(f"Task crashed with exception: {e}")
                import traceback
                traceback.print_exc()
        for task in pending:
            task.cancel()
        await websocket.close()
    



# Run FastAPI app
if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=5000, reload=False)
def should_log_transcript(call_control_id: Optional[str], role: Optional[str], transcript_text: str) -> bool:
    if not transcript_text:
        return False
    key = (call_control_id or "global", role or "unknown")
    cached = _transcript_cache.get(key)
    if cached == transcript_text:
        return False
    _transcript_cache[key] = transcript_text
    return True


def clear_transcript_cache(call_control_id: Optional[str]) -> None:
    if not call_control_id:
        return
    keys_to_delete = [key for key in _transcript_cache if key[0] == call_control_id]
    for key in keys_to_delete:
        _transcript_cache.pop(key, None)


async def trigger_telnyx_hangup(call_control_id: Optional[str]) -> None:
    if not call_control_id:
        transcript_logger.warning("No call_control_id available for Telnyx hangup")
        return

    api_key = os.getenv("TELNYX_API_KEY")
    if not api_key:
        transcript_logger.warning("TELNYX_API_KEY not set; skipping Telnyx hangup request")
        return

    url = f"https://api.telnyx.com/v2/calls/{call_control_id}/actions/hangup"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(url, headers=headers, json={})
            response.raise_for_status()
        transcript_logger.info(f"Issued Telnyx hangup for call {call_control_id}")
    except httpx.HTTPError as exc:
        transcript_logger.error(f"Failed Telnyx hangup for call {call_control_id}: {exc}")
