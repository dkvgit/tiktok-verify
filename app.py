import os
import secrets
import tempfile
import urllib.parse
import requests
from flask import Flask, redirect, render_template_string, request, send_from_directory, session

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET", secrets.token_hex(16))

CLIENT_KEY = os.environ.get("TIKTOK_CLIENT_KEY", "awxjat8pkcc8ry3e")
CLIENT_SECRET = os.environ.get("TIKTOK_CLIENT_SECRET", "")
REDIRECT_URI = os.environ.get("TIKTOK_REDIRECT_URI", "")
SCOPE = "user.info.basic,video.upload"
VERIFY_FILENAME = "tiktokLdXns8TyXA6IfrhHGspPWm2AVo15xjFI.txt"
VERIFY_FALLBACK_CONTENT = "tiktok-developers-site-verification=LdXns8TyXA6IfrhHGspPWm2AVo15xjFI\n"

HTML = """
<!doctype html><html><head><meta charset="utf-8"><title>LingDay</title></head><body>
<h1>LingDay — English Learning</h1>
{% if user %}<p>Привет, {{ user.display_name }}!</p>{% endif %}
<p><a href="/login">Continue with TikTok</a></p>
{% if user %}
<h2>Upload video</h2>
<form action="/upload" method="post" enctype="multipart/form-data">
  <input type="file" name="video" accept="video/mp4,video/mov" required>
  <button type="submit">Upload to TikTok</button>
</form>
{% endif %}
<p><a href="/terms.html">Terms of Service</a> | <a href="/privacy.html">Privacy Policy</a></p>
</body></html>
"""


@app.route("/")
def index():
    return render_template_string(HTML, user=session.get("user"))


@app.route(f"/{VERIFY_FILENAME}")
def tiktok_verify():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    file_path = os.path.join(base_dir, VERIFY_FILENAME)
    if os.path.isfile(file_path):
        return send_from_directory(base_dir, VERIFY_FILENAME)
    return VERIFY_FALLBACK_CONTENT, 200, {"Content-Type": "text/plain; charset=utf-8"}


@app.route("/login")
def login():
    state = secrets.token_urlsafe(16)
    session["state"] = state
    query = urllib.parse.urlencode(
        {
            "client_key": CLIENT_KEY,
            "scope": SCOPE,
            "redirect_uri": REDIRECT_URI,
            "state": state,
            "response_type": "code",
        }
    )
    url = f"https://www.tiktok.com/v2/auth/authorize/?{query}"
    return redirect(url)


@app.route("/callback")
def callback():
    code = request.args.get("code")
    state = request.args.get("state")
    if state != session.get("state"):
        return "state mismatch", 400
    r = requests.post(
        "https://open.tiktokapis.com/v2/oauth/token/",
        data={
            "client_key": CLIENT_KEY,
            "client_secret": CLIENT_SECRET,
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": REDIRECT_URI,
        },
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=30,
    )
    data = r.json()
    token = data.get("access_token")
    if not token:
        return f"token error: {data}", 400
    session["token"] = token
    r2 = requests.get(
        "https://open.tiktokapis.com/v2/user/info/?fields=open_id,display_name,avatar_url",
        headers={"Authorization": f"Bearer {token}"},
        timeout=30,
    )
    user = r2.json().get("data", {}).get("user", {})
    session["user"] = user
    return redirect("/")


@app.route("/terms.html")
def terms():
    return send_from_directory(os.path.dirname(os.path.abspath(__file__)), "terms.html")


@app.route("/privacy.html")
def privacy():
    return send_from_directory(os.path.dirname(os.path.abspath(__file__)), "privacy.html")


@app.route("/upload", methods=["POST"])
def upload():
    token = session.get("token")
    if not token:
        return "not logged in", 401
    f = request.files.get("video")
    if not f:
        return "no file", 400

    suffix = os.path.splitext(f.filename or "video.mp4")[1].lower() or ".mp4"
    content_type = "video/quicktime" if suffix == ".mov" else "video/mp4"

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp_path = tmp.name
            f.save(tmp_path)

        size = os.path.getsize(tmp_path)
        init_resp = requests.post(
            "https://open.tiktokapis.com/v2/post/publish/inbox/video/init/",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            json={
                "source_info": {
                    "source": "FILE_UPLOAD",
                    "video_size": size,
                    "chunk_size": size,
                    "total_chunk_count": 1,
                }
            },
            timeout=30,
        )
        init = init_resp.json()
        upload_url = (init.get("data") or {}).get("upload_url")
        if not upload_url:
            return f"init error: {init}", 400

        with open(tmp_path, "rb") as fh:
            put_resp = requests.put(
                upload_url,
                data=fh,
                headers={
                    "Content-Type": content_type,
                    "Content-Length": str(size),
                    "Content-Range": f"bytes 0-{size - 1}/{size}",
                },
                timeout=120,
            )
        if put_resp.status_code not in (200, 201, 204):
            return f"upload error: {put_resp.status_code} {put_resp.text}", 400
        return "Uploaded to TikTok Inbox"
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
