from pathlib import Path

from fastapi.testclient import TestClient

from fundamenta.api.app import create_app
from fundamenta.config import Settings


def test_spa_fallback_serve_index_e_preserva_404_da_api(tmp_path: Path):
    (tmp_path / "index.html").write_text("<html>spa</html>")
    (tmp_path / "app.js").write_text("console.log(1)")
    settings = Settings(
        database_url="postgresql+psycopg://x:x@localhost/x",
        jwt_secret="segredo-de-teste-com-mais-de-32-caracteres!",
        static_dir=tmp_path,
    )  # type: ignore[call-arg]
    with TestClient(create_app(settings)) as c:
        assert c.get("/").text == "<html>spa</html>"
        assert c.get("/casos/1").text == "<html>spa</html>"
        assert c.get("/app.js").text == "console.log(1)"
        r = c.get("/api/nao-existe")
        assert r.status_code == 404
        assert r.json()["detail"]
