from flask import Flask, jsonify, request, send_from_directory
import os
from flask_swagger_ui import get_swaggerui_blueprint

from azure.eventhub import EventHubProducerClient, EventData, TransportType
from dotenv import load_dotenv
load_dotenv()


CONNECTION_STR = os.getenv("EVENT_HUB_CONN_STR")
EVENTHUB_NAME = os.getenv("EVENT_HUB_NAME")

app = Flask(__name__, static_folder='.', static_url_path='')


def send_event_hub_message(message: str):
    
    producer = EventHubProducerClient.from_connection_string(
        conn_str=CONNECTION_STR,
        eventhub_name=EVENTHUB_NAME
    )

    with producer:
        event_data_batch = producer.create_batch()
        event_data_batch.add(EventData(message))
        try:
            producer.send_batch(event_data_batch)
        except Exception as ex:
            raise RuntimeError(
                "Failed to send to Event Hubs. If you're on a restricted network, set EVENT_HUB_TRANSPORT=websockets "
                "(uses port 443) or ensure outbound to 5671/443 is allowed. Original error: "
                f"{ex}"
            ) from ex


@app.route('/')
def root():
    filename = 'index.html'
    return send_from_directory('./html', filename)

@app.route('/api/sendTextMessage', methods=['POST'])
def send_text_message():
    """Endpoint to send a text message to Event Hub.
    Expects a JSON payload with a 'message' field.
    """
    data = request.get_json()
    if not data or 'message' not in data:
        return jsonify({"error": "Missing 'message' in request body"}), 400

    message = data['message']
    try:
        send_event_hub_message(message)
    except Exception as ex:
        return jsonify({"error": str(ex)}), 500
    # For this example, we'll just return the message back.

    return jsonify({"status": "Message sent", "message": message})

@app.route('/api/sendBulkMessages', methods=['POST'])
def send_bulk_messages():
    """Endpoint to send multiple text messages to Event Hub.
    Expects a JSON payload with a 'message' field (string) and a 'count' field (integer).
    """
    data = request.get_json()
    if not data or 'message' not in data:
        return jsonify({"error": "Missing 'message' in request body"}), 400
    message = data['message']
    count = data.get('count', 1)
    errors = []
    for _i in range(count):
        try:
            send_event_hub_message(message + f" #{_i+1}")
        except Exception as ex:
            errors.append({"message": message, "error": str(ex)})

    if errors:
        return jsonify({"status": "Some messages failed", "errors": errors}), 500

    return jsonify({"status": "All messages sent", "count": count})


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
            "title": "Event Hub Producer API",
            "version": "1.1",
            "description": "Simple example API"
        },
        "servers": [{"url": request.host_url.rstrip('/') }],
        "components": {
            "schemas": {
                "SendTextMessageRequest": {
                    "type": "object",
                    "properties": {"message": {"type": "string"}},
                    "required": ["message"],
                    "additionalProperties": False,
                },
                "SendTextMessageResponse": {
                    "type": "object",
                    "properties": {
                        "status": {"type": "string"},
                        "message": {"type": "string"},
                    },
                    "required": ["status", "message"],
                    "additionalProperties": True,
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
            "/api/sendTextMessage": {
                "post": {
                    "summary": "Send a text message to Event Hub",
                    "requestBody": {
                        "required": True,
                        "content": {
                            "application/json": {
                                "schema": {"$ref": "#/components/schemas/SendTextMessageRequest"}
                            }
                        },
                    },
                    "responses": {
                        "200": {
                            "description": "OK",
                            "content": {
                                "application/json": {
                                    "schema": {"$ref": "#/components/schemas/SendTextMessageResponse"}
                                }
                            },
                        },
                        "400": {"description": "Bad Request"},
                        "500": {"description": "Server Error"},
                    },
                }
            },
            "/api/sendBulkMessages": {
                "post": {
                    "summary": "Send multiple text messages to Event Hub",
                    "requestBody": {
                        "required": True,
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "properties": {
                                        "message": {"type": "string"},
                                        "count": {"type": "integer"}
                                    },
                                    "required": ["message", "count"],
                                    "additionalProperties": False
                                }
                            }
                        },
                    },
                    "responses": {
                        "200": {
                            "description": "OK",
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {
                                            "status": {"type": "string"},
                                            "count": {"type": "integer"}
                                        },
                                        "required": ["status", "count"],
                                        "additionalProperties": True,
                                    }
                                }
                            },
                        },
                        "400": {"description": "Bad Request"},
                        "500": {"description": "Server Error"},
                    },
                }
            },
            "/openapi.json": {
                "get": {
                    "summary": "Get OpenAPI spec",
                    "responses": {"200": {"description": "OK"}},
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


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8080)