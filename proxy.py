import sys
from urllib.parse import urlsplit
import random
import threading
import time

import requests
from flask import Flask, Response, jsonify, request
from werkzeug.serving import make_server


app = Flask(__name__)
app.json.ensure_ascii = False

MAX_BACKENDS = 10
CONNECT_TIMEOUT = 1.5
READ_TIMEOUT = 3.0
TOTAL_DEADLINE = 8.0

backends: dict[str, dict] = {}
backends_lock = threading.Lock()

def acquire_backend() -> tuple[str, str] | None:
    with backends_lock:
        if not backends:
            return None
        min_count = min(item["requests_count"] for item in backends.values())
        candidates = [(bid, item["url"]) for bid, item in backends.items() if item["requests_count"] == min_count]
        backend_id, url = random.choice(candidates)
        backends[backend_id]["requests_count"] += 1
        return backend_id, url


def drop_backend(backend_id: str) -> None:
    with backends_lock:
        backends.pop(backend_id, None)


# Единый формат ошибки
def json_error(message: str, code: int):
    return jsonify(error=message), code

# я незнаю можно ли создавать еще файлы в проекте, поэтому пускай повторяется
def read_port() -> int:
    while True:
        raw = input("Введите порт прокси: ").strip()
        try:
            port = int(raw)
        except ValueError:
            print("Неверный порт: нужно целое число от 1 до 65535")
            continue
        if 1 <= port <= 65535:
            return port
        print("Неверный порт: нужно целое число от 1 до 65535")

def validate_url(url: str) -> str | None:
    # Возвращает текст ошибки или none, если URL валидный
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return "URL должен иметь вид http://host:port"
    try:
        port = parts.port
    except ValueError:
        return "Некорректный порт в URL"
    if port is not None and not 0 < port <= 65535:
        return "Порт в URL вне диапазона от 1 до 65535"
    if parts.path not in ("", "/") or parts.query or parts.fragment:
        return "URL должен указывать на корень, без пути и параметров"
    return None

@app.route("/register", methods=["POST"])
def register():
    data = request.get_json(silent=True, force=True) # чтобы самому ошибки прописать
    if not isinstance(data, dict):
        return json_error("Тело запроса должно быть JSON-объектом", 400)
    backend_id = data.get("id")
    url = data.get("url")

    if not isinstance(backend_id, str) or not backend_id.strip():
        return json_error("Поле 'id' обязательно и должно быть непустой строкой", 400)
    
    if not isinstance(url, str) or not url.strip():
        return json_error("Поле 'url' обязательно и должно быть непустой строкой", 400)

    url = url.strip()
    error = validate_url(url)
    if error:
        return json_error(error, 400)

    url = url.rstrip("/")
    with backends_lock:
        if backend_id in backends:
            return json_error(f"Бэкенд с id '{backend_id}' уже зарегистрирован", 409)
        
        if any(b["url"] == url for b in backends.values()):
            return json_error(f"Бэкенд с url '{url}' уже зарегистрирован", 409)

        if len(backends) >= MAX_BACKENDS:
            return json_error(f"Достигнут лимит: не более {MAX_BACKENDS} бэкендов", 409)

        backends[backend_id] = {"url": url, "requests_count": 0}
    return jsonify(status="ok", id=backend_id, url=url, requests_count=0), 200

@app.post("/unregister")
def unregister():
    data = request.get_json(silent=True, force=True)
    if not isinstance(data, dict):
        return json_error("Тело запроса должно быть JSON-объектом", 400)
    backend_id = data.get("id")
    if not isinstance(backend_id, str) or not backend_id.strip():
        return json_error("Поле 'id' обязательно и должно быть непустой строкой", 400)
    with backends_lock:
        if backend_id not in backends:
            return json_error(f"Бэкенд с id '{backend_id}' не найден", 404)
        del backends[backend_id]
    return jsonify(status="ok", id=backend_id), 200


@app.route("/handle", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
def handle():
    body = request.get_data()
    content_type = request.headers.get("Content-Type", "application/json")
    deadline = time.monotonic() + TOTAL_DEADLINE

    while True:
        picked = acquire_backend()
        if picked is None:
            return json_error("Нет доступных бэкендов", 503)
        backend_id, base_url = picked
        try:
            resp = requests.request(
                request.method,
                f"{base_url}/handle",
                data=body,
                headers={"Content-Type": content_type},
                timeout=(CONNECT_TIMEOUT, READ_TIMEOUT)
            )
        except requests.RequestException:
            drop_backend(backend_id)
            if time.monotonic() > deadline:
                return json_error("Все бэкенды недоступны: превышено время ожидания", 504)
            continue
        return Response(resp.content, status=resp.status_code, content_type=resp.headers.get(
            "Content-Type", "application/json"
        ))


def main():
    port = read_port()
    try:
        srv = make_server("127.0.0.1", port, app, threaded=True)
    except (OSError, SystemExit) as e:
        reason = e.strerror if isinstance(e, OSError) else "порт уже занят"
        print(f"Не удалось запустить прокси на порту {port}: {reason}")
        sys.exit(1)

    print(f"Прокси слушает порт {port}")
    srv.serve_forever()


if __name__ == "__main__":
    main()