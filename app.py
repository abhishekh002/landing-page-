import mimetypes
import os

from flask import Flask, render_template, request, jsonify

from agent import ask_sync

# Some Windows Python installations omit WebP from their MIME database.
mimetypes.add_type("image/webp", ".webp")
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 96 * 1024


@app.route('/')
def home():
    return render_template('index.html')

@app.route('/api/chat', methods=['POST'])
def chat():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("message"), str):
        return jsonify(error="Message is required"), 400
    message = data["message"].strip()
    if not message or len(message) > 1000:
        return jsonify(error="Enter a question of up to 1000 characters."), 400

    history = data.get("history", [])
    if not isinstance(history, list) or len(history) > 4:
        return jsonify(error="Invalid chat history."), 400
    for turn in history:
        if not isinstance(turn, dict):
            return jsonify(error="Invalid chat history."), 400
        for name, limit in (("question", 1000), ("answer", 2000)):
            value = turn.get(name)
            if not isinstance(value, str) or not value.strip() or len(value) > limit:
                return jsonify(error="Invalid chat history."), 400
    try:
        return jsonify(response=ask_sync(message, history))
    except Exception as exc:
        # Provider exceptions may include sensitive request details.
        status = getattr(exc, "code", None)
        app.logger.warning("Help failed (%s)", type(exc).__name__)
        if status == 429:
            return jsonify(error="Chat is busy. Please try again shortly."), 429
        return jsonify(error="Nexusclass Help is temporarily unavailable. Please try again."), 503


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "5002")),
        debug=os.environ.get("FLASK_DEBUG", "").lower() == "true",
    )
