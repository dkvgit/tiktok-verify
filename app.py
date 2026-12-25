import os, secrets, requests
from flask import Flask, redirect, request, session, render_template_string, send_from_directory

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET", secrets.token_hex(16))

CLIENT_KEY = os.environ.get("TIKTOK_CLIENT_KEY", "awxjat8pkcc8ry3e")
CLIENT_SECRET = os.environ.get("TIKTOK_CLIENT_SECRET", "")
REDIRECT_URI = os.environ.get("TIKTOK_REDIRECT_URI", "")
SCOPE = "user.info.basic,video.upload"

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
</body></html>
"""

@app.route("/")
def index():
    return render_template_string(HTML, user=session.get("user"))

@app.route("/tiktokm07nHZ02yWPIReS2wWM7jfVo6krMOCdr.txt")
def tiktok_verify():
    return send_from_directory(os.path.dirname(os.path.abspath(__file__)),
                               "tiktokm07nHZ02yWPIReS2wWM7jfVo6krMOCdr.txt")

@app.route("/login")
def login():
    state = secrets.token_urlsafe(16)
    session["state"] = state
    url = (
        "https://www.tiktok.com/v2/auth/authorize/"
        f"?client_key={CLIENT_KEY}&scope={SCOPE}"
        f"&redirect_uri={REDIRECT_URI}&state={state}&response_type=code"
    )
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
    )
    data = r.json()
    token = data.get("access_token")
    if not token:
        return f"token error: {data}", 400
    session["token"] = token
    r2 = requests.get(
        "https://open.tiktokapis.com/v2/user/info/?fields=open_id,display_name,avatar_url",
        headers={"Authorization": f"Bearer {token}"},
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
    f.save("tmp.mp4")
    size = os.path.getsize("tmp.mp4")
    init = requests.post(
        "https://open.tiktokapis.com/v2/post/publish/inbox/video/init/",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        json={"source_info": {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": size, "total_chunk_count": 1}},
    ).json()
    upload_url = init["data"]["upload_url"]
    with open("tmp.mp4", "rb") as fh:
        requests.put(upload_url, data=fh, headers={"Content-Range": f"bytes 0-{size-1}/{size}"})
    return "Uploaded to TikTok Inbox"

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
