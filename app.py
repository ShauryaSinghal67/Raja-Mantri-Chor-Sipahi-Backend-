from flask import Flask, request, jsonify
import uuid
from datetime import datetime
import random

app = Flask(__name__)

DB = {
    "rooms": {}  # rooms[roomId] = { id, players: [{id,name,role,points}], state, guess, createdAt }
}

BASE_POINTS = {"Raja": 1000, "Mantri": 800, "Sipahi": 500, "Chor": 0}


def now_iso():
    return datetime.utcnow().isoformat() + "Z"

def make_id():
    return uuid.uuid4().hex[:8]

def shuffle_list(lst):
    random.shuffle(lst)

def find_player(room, player_id):
    for p in room["players"]:
        if p["id"] == player_id:
            return p
    return None

def assign_roles(players):
    roles = ["Raja", "Mantri", "Sipahi", "Chor"]
    shuffle_list(roles)
    for i, p in enumerate(players):
        p["role"] = roles[i]
        p["points"] = BASE_POINTS[roles[i]]


@app.route("/room/create", methods=["POST"])
def create_room():
    data = request.get_json(force=True)
    name = data.get("name", "").strip()
    if not name:
        return jsonify({"error": "Provide name in body"}), 400

    room_id = make_id()
    player_id = make_id()
    player = {"id": player_id, "name": name, "role": None, "points": 0}
    DB["rooms"][room_id] = {
        "id": room_id,
        "players": [player],
        "state": "waiting",
        "guess": None,
        "createdAt": now_iso()
    }
    return jsonify({"roomId": room_id, "playerId": player_id, "message": "Room created. Share roomId so others can join."})

@app.route("/room/join", methods=["POST"])
def join_room():
    data = request.get_json(force=True)
    room_id = data.get("roomId", "").strip()
    name = data.get("name", "").strip()
    if not room_id or not name:
        return jsonify({"error": "Provide roomId and name"}), 400

    room = DB["rooms"].get(room_id)
    if not room:
        return jsonify({"error": "Room not found"}), 404
    if len(room["players"]) >= 4:
        return jsonify({"error": "Room is full (max 4 players)"}), 400

    player_id = make_id()
    player = {"id": player_id, "name": name, "role": None, "points": 0}
    room["players"].append(player)
    room["state"] = "waiting"
    return jsonify({"roomId": room_id, "playerId": player_id, "message": "Joined room"})

@app.route("/room/players/<room_id>", methods=["GET"])
def players(room_id):
    room = DB["rooms"].get(room_id)
    if not room:
        return jsonify({"error": "Room not found"}), 404
    simple = [{"id": p["id"], "name": p["name"]} for p in room["players"]]
    return jsonify({"roomId": room_id, "players": simple})

@app.route("/room/assign/<room_id>", methods=["POST"])
def assign(room_id):
    room = DB["rooms"].get(room_id)
    if not room:
        return jsonify({"error": "Room not found"}), 404
    if len(room["players"]) != 4:
        return jsonify({"error": "Need 4 players to assign roles"}), 400

    assign_roles(room["players"])
    room["state"] = "assigned"
    room["guess"] = None
    return jsonify({"message": "Roles assigned. Each player can call GET /role/me/<roomId>/<playerId> to see role."})


@app.route("/role/me/<room_id>/<player_id>", methods=["GET"])
def role_me(room_id, player_id):
    room = DB["rooms"].get(room_id)
    if not room:
        return jsonify({"error": "Room not found"}), 404
    player = find_player(room, player_id)
    if not player:
        return jsonify({"error": "Player not found"}), 404
    return jsonify({"playerId": player["id"], "name": player["name"], "role": player["role"], "points": player["points"]})

@app.route("/guess/<room_id>", methods=["POST"])
def guess(room_id):
    data = request.get_json(force=True)
    mantri_id = data.get("mantriId", "").strip()
    guessed_id = data.get("guessedPlayerId", "").strip()

    room = DB["rooms"].get(room_id)
    if not room:
        return jsonify({"error": "Room not found"}), 404
    if room["state"] != "assigned":
        return jsonify({"error": "Roles not assigned or round already guessed"}), 400

    mantri = find_player(room, mantri_id)
    if not mantri:
        return jsonify({"error": "Mantri not found"}), 404
    if mantri.get("role") != "Mantri":
        return jsonify({"error": "Only Mantri can guess"}), 400

    guessed = find_player(room, guessed_id)
    if not guessed:
        return jsonify({"error": "Guessed player not found"}), 404

    correct = (guessed.get("role") == "Chor")
    room["guess"] = {"by": mantri_id, "guessed": guessed_id, "correct": correct, "time": now_iso()}
    room["state"] = "guessed"

    # Simple scoring rule:
    # if wrong -> give Chor +300
    if not correct:
        for p in room["players"]:
            if p.get("role") == "Chor":
                p["points"] = p.get("points", 0) + 300

    return jsonify({"correct": correct, "message": "Correct guess!" if correct else "Wrong guess. Chor steals points."})

@app.route("/result/<room_id>", methods=["GET"])
def result(room_id):
    room = DB["rooms"].get(room_id)
    if not room:
        return jsonify({"error": "Room not found"}), 404
    players = [{"id": p["id"], "name": p["name"], "role": p.get("role"), "points": p.get("points", 0)} for p in room["players"]]
    return jsonify({"roomId": room_id, "state": room["state"], "players": players, "guess": room.get("guess")})

@app.route("/leaderboard/<room_id>", methods=["GET"])
def leaderboard(room_id):
    room = DB["rooms"].get(room_id)
    if not room:
        return jsonify({"error": "Room not found"}), 404
    sorted_players = sorted(room["players"], key=lambda x: x.get("points", 0), reverse=True)
    lb = [{"name": p["name"], "points": p.get("points", 0)} for p in sorted_players]
    return jsonify({"roomId": room_id, "leaderboard": lb})


@app.route("/room/reset/<room_id>", methods=["POST"])
def reset_room(room_id):
    room = DB["rooms"].get(room_id)
    if not room:
        return jsonify({"error": "Room not found"}), 404
    for p in room["players"]:
        p["role"] = None
        p["points"] = 0
    room["state"] = "waiting"
    room["guess"] = None
    return jsonify({"message": "Room reset"})

@app.route("/room/<room_id>", methods=["DELETE"])
def delete_room(room_id):
    if room_id not in DB["rooms"]:
        return jsonify({"error": "Room not found"}), 404
    del DB["rooms"][room_id]
    return jsonify({"message": "Room deleted"})

if __name__ == "__main__":
    # debug True shows errors which is useful for testing
    app.run(host="0.0.0.0", port=3000, debug=True)
