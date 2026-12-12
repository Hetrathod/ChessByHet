"""Rooms and rules for chessByHet. No network code here, so it is easy to test."""
import re
import secrets
import string
import threading

import chess

CODE_CHARS = string.ascii_uppercase + string.digits
UCI = re.compile(r"[a-h][1-8][a-h][1-8][qrbn]?")


def other(color):
    return "black" if color == "white" else "white"


def color_name(chess_color):
    return "white" if chess_color == chess.WHITE else "black"


def clean_name(value):
    return str(value or "").strip()[:20] or "Guest"


class Player:
    """One connected browser. `send` is a callable that delivers a dict to that browser."""

    def __init__(self, send):
        self._send = send
        self.name = "Guest"
        self.room = None
        self.color = None

    def send(self, msg):
        try:
            self._send(msg)
        except Exception:
            pass  # the socket is closing; leave() will clean up


class Room:
    def __init__(self, code):
        self.code = code
        self.board = chess.Board()
        self.players = {}  # "white" | "black" -> Player
        self.started = False  # True once the second player has joined
        self.forfeit = None  # (status, winner) after resign or disconnect
        self.last_move = None

    def is_over(self):
        return self.forfeit is not None or (self.started and self.board.is_game_over())

    def snapshot(self):
        board = self.board
        status, winner = "playing", None
        if self.forfeit:
            status, winner = self.forfeit
        elif not self.started:
            status = "waiting"
        elif board.is_checkmate():
            status, winner = "checkmate", color_name(not board.turn)
        elif board.is_stalemate():
            status = "stalemate"
        elif board.is_game_over():
            status = "draw"
        return {
            "type": "state",
            "code": self.code,
            "names": {color: p.name for color, p in self.players.items()},
            "fen": board.fen(),
            "turn": color_name(board.turn),
            "status": status,
            "winner": winner,
            "in_check": board.is_check(),
            "last_move": self.last_move,
        }

    def broadcast(self):
        msg = self.snapshot()
        for player in list(self.players.values()):
            player.send(msg)


class Lobby:
    """Holds every room. Each public method takes the lock, since each browser runs on its own thread."""

    def __init__(self):
        self.rooms = {}
        self.lock = threading.RLock()

    def handle(self, player, msg):
        """Apply one client message. Returns an error string, or None on success."""
        with self.lock:
            if not isinstance(msg, dict):
                return "malformed message"
            kind = msg.get("type")
            if kind == "create":
                return self._create(player, msg.get("name"))
            if kind == "join":
                return self._join(player, msg.get("code"), msg.get("name"))
            if kind == "move":
                return self._move(player, str(msg.get("uci", "")))
            if kind == "resign":
                return self._resign(player)
            return f"unknown message type: {kind}"

    def leave(self, player):
        with self.lock:
            room = player.room
            if room is None:
                return
            room.players.pop(player.color, None)
            player.room = None
            if not room.players:
                self.rooms.pop(room.code, None)
                return
            if room.started and not room.is_over():
                room.forfeit = ("disconnected", other(player.color))
            room.broadcast()

    def _new_code(self):
        while True:
            code = "".join(secrets.choice(CODE_CHARS) for _ in range(5))
            if code not in self.rooms:
                return code

    def _seat(self, player, room, color, name):
        room.players[color] = player
        player.room, player.color, player.name = room, color, clean_name(name)

    def _create(self, player, name):
        if player.room:
            return "you are already in a game"
        room = Room(self._new_code())
        self.rooms[room.code] = room
        self._seat(player, room, "white", name)
        player.send({"type": "joined", "code": room.code, "color": "white"})
        room.broadcast()
        return None

    def _join(self, player, code, name):
        if player.room:
            return "you are already in a game"
        room = self.rooms.get(str(code or "").strip().upper())
        if room is None:
            return "no game with that code"
        if len(room.players) == 2:
            return "that game is full"
        if room.is_over():
            return "that game has already ended"
        room.started = True
        self._seat(player, room, "black", name)
        player.send({"type": "joined", "code": room.code, "color": "black"})
        room.broadcast()
        return None

    def _move(self, player, uci):
        room = player.room
        if room is None:
            return "you are not in a game"
        if len(room.players) < 2:
            return "waiting for an opponent"
        if room.is_over():
            return "the game is over"
        if color_name(room.board.turn) != player.color:
            return "not your turn"
        if not UCI.fullmatch(uci):
            return "invalid move format"
        move = chess.Move.from_uci(uci)
        if move not in room.board.legal_moves:
            return "illegal move"
        room.board.push(move)
        room.last_move = uci
        room.broadcast()
        return None

    def _resign(self, player):
        room = player.room
        if room is None or not room.started or room.is_over():
            return "nothing to resign from"
        room.forfeit = ("resigned", other(player.color))
        room.broadcast()
        return None
