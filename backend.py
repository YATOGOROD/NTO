import uuid
import sys
from urllib.parse import urlsplit
import signal

from flask import Flask, jsonify
from werkzeug.serving import make_server
import requests

signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

app = Flask(__name__)
# для русского языка
app.json.ensure_ascii = False
BACKEND_ID = uuid.uuid4().hex

@app.route("/handle", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
def handle():
    return jsonify(
        message="PONG",
        backend_id=BACKEND_ID,
    )

# валидация получение порта
def read_port() -> int:
    #проверка порта
    message = "Неверный порт, введите число от 1 до 65535: "
    port = input("Введите порт: ")
    while True:
        try:
            if 0 < int(port) <= 65535:
                return int(port)
            port = input(message)
        except ValueError:
            port = input(message)
    
# валидация получение url 
def read_proxy_url() -> str:
    while True:
        raw = input("Введите URL прокси: ").strip()
        if "://" in raw:
            scheme = raw.split("://", 1)[0].lower()
            if scheme not in ("http", "https"):
                print("Поддерживаются только http:// и https://")
                continue
        else:
            raw = "http://" + raw
        parts = urlsplit(raw)
        try:
            port = parts.port
        except ValueError:
            port = -1

        if (not parts.hostname
                or (port is not None and not 0 < port <= 65535)
                or parts.path not in ("", "/")):
            print("Ошибка: нужен адрес вида http://127.0.0.1:8000")
            continue
            
        return f"{parts.scheme}://{parts.netloc}"




def main():
    port = read_port()
   
    url_proxy = read_proxy_url()
    try:
        srv = make_server("127.0.0.1",
                          port,
                          app,
                          threaded=True)
    except (OSError, SystemExit) as e:
        reason = e.strerror if isinstance(e, OSError) else "порт уже занят"
        print(f"Не удалось запустить сервер на порту {port}: {reason}")
        sys.exit(1)

    try:
        resp = requests.post(f"{url_proxy}/register",
                            json={"id": BACKEND_ID, "url": f"http://127.0.0.1:{port}"},
                            timeout=5,)

    except requests.RequestException as e:
        print(f"Не удалось зарегистрироваться на прокси: {e}", flush=True)
        sys.exit(1)
    
    if resp.status_code != 200:
        try:
            reason = resp.json().get("error", resp.text)
        except ValueError:
            reason = resp.text
        print(f"Регистрация отклонена (HTTP {resp.status_code}): {reason}", flush=True)
        sys.exit(1)
    print(f"Регистрация прошла успешно. id сервера: {BACKEND_ID}", flush=True)
    print(f"Сервер слушает порт {port}")
    try:
        srv.serve_forever()
    finally:
        try:
            requests.post(f"{url_proxy}/unregister",
                        json={"id": BACKEND_ID},
                        timeout=5)
            print("Регистрация снята", flush=True)
        except requests.RequestException as e:
            print(f"Не удалось снять регистрацию: {e}", flush=True)


if __name__ == "__main__":
    main()