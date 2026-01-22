from flask import Flask, jsonify, request, send_from_directory
import os
import threading
from collections import deque
from datetime import datetime, timezone
from flask_swagger_ui import get_swaggerui_blueprint

from azure.eventhub import EventHubConsumerClient, TransportType
from azure.eventhub.extensions.checkpointstoreblob import BlobCheckpointStore
from dotenv import load_dotenv
load_dotenv()


CONNECTION_STR = os.getenv("EVENT_HUB_CONN_STR")
EVENTHUB_NAME = os.getenv("EVENT_HUB_NAME")
CONSUMER_GROUP = os.getenv("EVENT_HUB_CONSUMER_GROUP", "$Default")
TRANSPORT = os.getenv("EVENT_HUB_TRANSPORT", "amqp")
storage_connection_str = os.getenv("STORAGE_CONNECTION_STR")
container_name = os.getenv("STORAGE_CONTAINER_NAME")

_messages = deque(maxlen=100)
_messages_lock = threading.Lock()
_receiver_thread = None
_receiver_started = threading.Event()

app = Flask(__name__, static_folder='.', static_url_path='')


def _get_transport_type() -> TransportType:
    if TRANSPORT.lower() == "websockets":
        return TransportType.AmqpOverWebsocket
    return TransportType.Amqp


def _append_message(payload: str, partition_id: str, sequence_number: int, enqueued_time: datetime):
    with _messages_lock:
        _messages.appendleft({
            "message": payload,
            "partitionId": partition_id,
            "sequenceNumber": sequence_number,
            "enqueuedTimeUtc": enqueued_time.astimezone(timezone.utc).isoformat(),
        })


def _on_event(partition_context, event):
    try:
        payload = event.body_as_str(encoding="UTF-8")
    except Exception:
        payload = str(event.body_as_str())

    print(payload, flush=True)
    _append_message(payload, partition_context.partition_id, event.sequence_number, event.enqueued_time)
    # Update checkpoint in the blob store so that the app can resume from this point if restarted.
    partition_context.update_checkpoint(event)  # Or update_checkpoint every N events for better performance.


def _start_receiver_loop():
    if _receiver_started.is_set():
        return
    _receiver_started.set()

    if not CONNECTION_STR or not EVENTHUB_NAME:
        print("Missing EVENT_HUB_CONN_STR or EVENT_HUB_NAME. Receiver not started.", flush=True)
        return

    checkpoint_store = BlobCheckpointStore.from_connection_string(
        storage_connection_str,
        container_name
    )

    client = EventHubConsumerClient.from_connection_string(
        conn_str=CONNECTION_STR,
        eventhub_name=EVENTHUB_NAME,
        consumer_group=CONSUMER_GROUP,
        transport_type=_get_transport_type(),
        checkpoint_store=checkpoint_store,
    )

    def _run():
        try:
            with client:
                client.receive(
                    on_event=_on_event,
                    starting_position="-1",
                )
        except Exception as ex:
            print(f"Event Hub receiver stopped with error: {ex}", flush=True)

    global _receiver_thread
    _receiver_thread = threading.Thread(target=_run, name="eventhub-receiver", daemon=True)
    _receiver_thread.start()


@app.route('/')
def root():
    filename = 'index.html'
    return send_from_directory('./html', filename)

@app.route('/api/messages', methods=['GET'])
def get_messages():
    """Return the latest 100 messages read from Event Hub."""
    with _messages_lock:
        return jsonify({"count": len(_messages), "messages": list(_messages)})


@app.route('/openapi.json')
def openapi_json():
    """Return a minimal OpenAPI spec for the simple API.

    This file builds a small, explicit OpenAPI document that documents the
    public endpoints in this app. It's intentionally tiny and hand-maintained
    so the project doesn't gain heavy dependencies.
    """
    spec = {
        "openapi": "3.0.2",
        "info": {
            "title": "Event Hub Consumer API",
            "version": "1.1",
            "description": "Simple example API"
        },
        "servers": [{"url": request.host_url.rstrip('/') }],
        "components": {
            "schemas": {
                "MessageItem": {
                    "type": "object",
                    "properties": {
                        "message": {"type": "string"},
                        "partitionId": {"type": "string"},
                        "sequenceNumber": {"type": "integer"},
                        "enqueuedTimeUtc": {"type": "string"},
                    },
                    "required": ["message", "partitionId", "sequenceNumber", "enqueuedTimeUtc"],
                    "additionalProperties": True,
                },
                "MessagesResponse": {
                    "type": "object",
                    "properties": {
                        "count": {"type": "integer"},
                        "messages": {
                            "type": "array",
                            "items": {"$ref": "#/components/schemas/MessageItem"}
                        },
                    },
                    "required": ["count", "messages"],
                    "additionalProperties": False,
                },
                "HealthResponse": {
                    "type": "object",
                    "properties": {"status": {"type": "string"}},
                    "required": ["status"],
                    "additionalProperties": False,
                },
            }
        },
        "paths": {
            "/": {
                "get": {
                    "summary": "Serve UI",
                    "responses": {"200": {"description": "OK"}},
                }
            },
            "/openapi.json": {
                "get": {
                    "summary": "Get OpenAPI spec",
                    "responses": {"200": {"description": "OK"}},
                }
            },
            "/api/messages": {
                "get": {
                    "summary": "Get latest 100 messages",
                    "responses": {
                        "200": {
                            "description": "OK",
                            "content": {
                                "application/json": {
                                    "schema": {"$ref": "#/components/schemas/MessagesResponse"}
                                }
                            },
                        }
                    },
                }
            },
            "/liveness": {
                "get": {
                    "summary": "Get liveness",
                    "responses": {
                        "200": {
                            "description": "OK",
                            "content": {"application/json": {"schema": {"$ref": "#/components/schemas/HealthResponse"}}},
                        },
                        "503": {"description": "Not Live"},
                    },
                }
            },
            "/readiness": {
                "get": {
                    "summary": "Get readiness",
                    "responses": {
                        "200": {
                            "description": "OK",
                            "content": {"application/json": {"schema": {"$ref": "#/components/schemas/HealthResponse"}}},
                        },
                        "503": {"description": "Not Ready"},
                    },
                }
            },
            "/started": {
                "get": {
                    "summary": "Get started",
                    "responses": {
                        "200": {
                            "description": "OK",
                            "content": {"application/json": {"schema": {"$ref": "#/components/schemas/HealthResponse"}}},
                        },
                        "503": {"description": "Not Started"},
                    },
                }
            }
            
        }
    }
    return jsonify(spec)


# Register Swagger UI at /docs with the generated /openapi.json
SWAGGER_URL = '/docs'
API_URL = '/openapi.json'
swaggerui_blueprint = get_swaggerui_blueprint(
    SWAGGER_URL,
    API_URL,
    config={
        'app_name': "Event Hub Producer API"
    }
)
app.register_blueprint(swaggerui_blueprint, url_prefix=SWAGGER_URL)


@app.route('/liveness', methods=['GET'])
def get_liveness():
    return jsonify({"status": "live"}), 200


@app.route('/readiness', methods=['GET'])
def get_readiness():
    return jsonify({"status": "ready"}), 200

@app.route('/started', methods=['GET'])
def get_started():
    return jsonify({"status": "started"}), 200


_start_receiver_loop()


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8080)