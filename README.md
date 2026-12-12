# chessByHet (Flask)

The same online chess game, written with Python, Flask and WebSockets. Players
enter a name, create a game or join with a 5-character code, and play in the
browser.

## Run it

Requires Python 3.10 or newer.

```
pip install -r requirements.txt
python app.py              # open http://localhost:8000 (set PORT to change it)
```

## Test

```
python -m unittest -v
```

## Files

- `game.py`: chess rules, rooms, and join/move/resign/leave logic (python-chess).
- `app.py`: Flask app. Serves the page at `/` and the game WebSocket at `/ws`.
- `static/index.html`: the browser game (chess.js for legal moves).
- `test_game.py`: rule tests plus an end-to-end WebSocket test.

## Protocol (JSON over WebSocket, path `/ws`)

Client to server: `create`, `join` (with `code`), `move` (`uci`, e.g. `e7e8q`), `resign`.
Server to client: `joined`, `state` (fen, status, names, turn, last_move, in_check), `error`.

## Limits

- Games live in memory; a restart ends them.
- No accounts, and anyone with a code can join that game.
- Flask's built-in server is for development. Use a production server with WebSocket support before putting this on the internet.
- The pygame desktop client from the original Python version is not included.
