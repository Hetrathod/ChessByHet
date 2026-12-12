"""Tests for the rules (game.py) and the Flask WebSocket protocol (app.py). Run: python -m unittest -v"""
import json
import threading
import unittest

from werkzeug.serving import make_server
from websockets.sync.client import connect

import app as web
from game import Lobby, Player


class FakePlayer(Player):
    def __init__(self):
        self.inbox = []
        super().__init__(self.inbox.append)

    def last(self, kind):
        return [m for m in self.inbox if m.get("type") == kind][-1]


def start_game():
    lobby = Lobby()
    white, black = FakePlayer(), FakePlayer()
    assert lobby.handle(white, {"type": "create", "name": "Alice"}) is None
    code = white.last("joined")["code"]
    assert lobby.handle(black, {"type": "join", "code": code.lower(), "name": "  Bob  "}) is None
    return lobby, white, black, code


class RulesTest(unittest.TestCase):
    def test_create_and_join_seat_both_players_with_names(self):
        _, white, black, code = start_game()
        self.assertEqual(black.color, "black")
        self.assertEqual(black.name, "Bob")
        state = white.last("state")
        self.assertEqual(state["status"], "playing")
        self.assertEqual(state["names"], {"white": "Alice", "black": "Bob"})
        self.assertEqual(len(code), 5)

    def test_moves_alternate_and_bad_moves_are_rejected(self):
        lobby, white, black, _ = start_game()
        self.assertEqual(lobby.handle(white, {"type": "move", "uci": "e2e5"}), "illegal move")
        self.assertEqual(lobby.handle(black, {"type": "move", "uci": "e7e5"}), "not your turn")
        self.assertEqual(lobby.handle(white, {"type": "move", "uci": "zzzz"}), "invalid move format")
        self.assertIsNone(lobby.handle(white, {"type": "move", "uci": "e2e4"}))
        state = black.last("state")
        self.assertEqual((state["turn"], state["last_move"]), ("black", "e2e4"))

    def test_checkmate_is_detected(self):
        lobby, white, black, _ = start_game()
        for player, uci in [(white, "f2f3"), (black, "e7e5"), (white, "g2g4"), (black, "d8h4")]:
            lobby.handle(player, {"type": "move", "uci": uci})
        state = white.last("state")
        self.assertEqual((state["status"], state["winner"]), ("checkmate", "black"))

    def test_resign_ends_game(self):
        lobby, white, black, _ = start_game()
        self.assertIsNone(lobby.handle(black, {"type": "resign"}))
        state = white.last("state")
        self.assertEqual((state["status"], state["winner"]), ("resigned", "white"))

    def test_leaving_a_running_game_forfeits_it_and_empty_rooms_are_removed(self):
        lobby, white, black, code = start_game()
        lobby.leave(black)
        state = white.last("state")
        self.assertEqual((state["status"], state["winner"]), ("disconnected", "white"))
        lobby.leave(white)
        self.assertNotIn(code, lobby.rooms)

    def test_full_and_unknown_rooms_and_bad_input(self):
        lobby, _, _, code = start_game()
        self.assertEqual(lobby.handle(FakePlayer(), {"type": "join", "code": code, "name": "Eve"}), "that game is full")
        self.assertEqual(lobby.handle(FakePlayer(), {"type": "join", "code": "NOPE1"}), "no game with that code")
        self.assertEqual(lobby.handle(FakePlayer(), None), "malformed message")
        self.assertIn("unknown", lobby.handle(FakePlayer(), {"type": "bogus"}))


class WebSocketTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = make_server("127.0.0.1", 0, web.app, threaded=True)
        cls.url = f"ws://127.0.0.1:{cls.server.server_port}/ws"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def recv_type(self, ws, kind):
        while True:
            msg = json.loads(ws.recv(timeout=5))
            if msg["type"] == kind:
                return msg

    def test_protocol_end_to_end(self):
        with connect(self.url) as a, connect(self.url) as b:
            a.send(json.dumps({"type": "create", "name": "Alice"}))
            code = self.recv_type(a, "joined")["code"]
            self.recv_type(a, "state")  # the "waiting" state
            b.send(json.dumps({"type": "join", "name": "Bob", "code": code}))
            self.assertEqual(self.recv_type(b, "joined")["color"], "black")
            self.recv_type(b, "state")  # the join state
            self.assertEqual(self.recv_type(a, "state")["names"]["black"], "Bob")
            a.send(json.dumps({"type": "move", "uci": "e2e4"}))
            self.assertEqual(self.recv_type(b, "state")["last_move"], "e2e4")
            b.send("not json")
            self.assertEqual(self.recv_type(b, "error")["message"], "malformed message")


if __name__ == "__main__":
    unittest.main()
