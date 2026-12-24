from pathlib import Path

from flask import Flask, jsonify, make_response, render_template, request
from werkzeug.exceptions import HTTPException, RequestEntityTooLarge

from .routes.analysis_routes import analysis_bp
from .routes.health_routes import health_bp


def create_app():
    app = Flask(__name__)

    app.config["UPLOAD_FOLDER"] = str(
        Path(app.root_path).parent / "app" / "uploads"
    )

    app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024
    app.config["TEMPLATES_AUTO_RELOAD"] = True

    app.register_blueprint(analysis_bp)
    app.register_blueprint(health_bp)

    @app.route("/")
    def index():
        response = make_response(render_template("index.html"))
        # The HTML shell must never be served from cache: a stale copy would
        # pin the browser to an old app.js with outdated error handling.
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        return response

    # ------------------------------------------------------------------
    # Error handling: API clients always get JSON, never a stack trace.
    # Browser-facing routes keep a plain HTML error page.
    # ------------------------------------------------------------------
    def _is_api() -> bool:
        return request.path.startswith("/api/")

    def _html_error(code: int, title: str):
        body = f"<!doctype html><html><head><title>{code} {title}</title></head>" \
               f"<body><h1>{code} {title}</h1></body></html>"
        return body, code, {"Content-Type": "text/html; charset=utf-8"}

    @app.errorhandler(RequestEntityTooLarge)
    def handle_too_large(_error):
        if _is_api():
            return jsonify({
                "success": False,
                "status": "error",
                "message": "Image is too large. Maximum size is 10 MB.",
            }), 413
        return _html_error(413, "Request Entity Too Large")

    @app.errorhandler(HTTPException)
    def handle_http_exception(error):
        payload = {
            "success": False,
            "status": "error",
            "message": error.description or "The request could not be completed.",
        }
        if _is_api():
            return jsonify(payload), error.code
        return _html_error(error.code, error.name)

    @app.errorhandler(Exception)
    def handle_unexpected_error(error):
        # Log server-side, answer generically — never leak internals.
        app.logger.exception("Unhandled application error")
        if _is_api():
            return jsonify({
                "success": False,
                "status": "error",
                "message": "An unexpected error occurred. Please try again.",
            }), 500
        return _html_error(500, "Internal Server Error")

    return app
