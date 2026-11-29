import sys
from urllib.parse import urlsplit

from flask import Flask, jsonify, request
from werkzeug.serving import make_server


app = Flask(__name__)
app.json.ensure_ascii = False
MAX_BACKENDS = 10


# id -> {"url": str, "requests_count": int}
# TODO(A): заменить на потокобезопасный BackendRegistry (Lock, atomарный acquire,
#          random.choice при равных счётчиках, тесты на распределение)
backends: dict[str, dict] = {}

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
    if backend_id not in backends:
        return json_error(f"Бэкенд с id '{backend_id}' не найден", 404)
    del backends[backend_id]
    return jsonify(status="ok", id=backend_id), 200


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