import json
import threading
import urllib.request
from io import BytesIO

from PIL import Image

from chronomap.studio import create_studio_server


def test_studio_serves_html_and_preview_png() -> None:
    server = create_studio_server("127.0.0.1", 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address[:2]
    base = f"http://{host}:{port}"
    try:
        with urllib.request.urlopen(base + "/", timeout=10) as response:
            html = response.read().decode("utf-8")
            assert response.status == 200
            assert "text/html" in response.headers.get("Content-Type", "")
            assert "chronomap studio" in html
            assert "Copy CLI Command" in html
            assert 'id="year"' in html
            assert 'step = 1' in html

        with urllib.request.urlopen(base + "/favicon.ico", timeout=10) as response:
            assert response.status == 204

        payload = json.dumps(
            {
                "preset": "roman-empire",
                "theme": "parchment",
                "projection": "equirectangular",
                "year": 117,
                "dpi": 96,
                "grain": 1.0,
                "border_width": 2,
                "font_scale": 1.0,
                "metric_hud": True,
                "width": 480,
                "height": 270,
            }
        ).encode("utf-8")
        request = urllib.request.Request(
            base + "/api/preview",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            png = response.read()
            assert response.status == 200
            assert response.headers.get("Content-Type") == "image/png"
            assert png.startswith(b"\x89PNG\r\n\x1a\n")
            image = Image.open(BytesIO(png))
            assert image.size == (480, 270)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        assert not thread.is_alive()
