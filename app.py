"""chessByHet web server (Flask). Run: python app.py  then open http://localhost:8000"""
import json
import os

from flask import Flask, send_from_directory
from flask_sock import Sock

from game import Lobby, Player

BASE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(BASE, "static")

app = Flask(__name__, static_folder=STATIC, static_url_path="")
sock = Sock(app)
lobby = Lobby()


@app.route("/")
def index():
    return send_from_directory(STATIC, "index.html")


@sock.route("/ws")
def game_socket(ws):
    player = Player(lambda msg: ws.send(json.dumps(msg)))
    try:
        while True:
            raw = ws.receive()
            try:
                msg = json.loads(raw)
            except (TypeError, ValueError):
                msg = None
            error = lobby.handle(player, msg)
            if error:
                player.send({"type": "error", "message": error})
    finally:
        lobby.leave(player)  # runs when the browser disconnects


if __name__ == "__main__":
    app.run(port=int(os.environ.get("PORT", 8000)))
