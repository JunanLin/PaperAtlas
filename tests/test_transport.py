import pytest

from atlas.review import generate
from atlas.transport import address, request


def test_tailscale(monkeypatch):
    cfg = dict(route="tailscale", station="100.80.10.1", strata_port=8080, model="demo")
    cfg["endpoint"] = address(cfg)
    quote = "A passage that appears on page one."

    calls = []

    class Response:
        status_code = 200

        def json(self):
            import json

            fields = (
                dict(
                    sections=[
                        dict(heading=h, text="Summary", page=1, quote=quote)
                        for h in ["First", "Second"]
                    ]
                )
                if len(calls) == 1
                else dict(
                    slides=[
                        dict(
                            headline="Title",
                            points=[
                                dict(label="Observation", text="Example", section=1)
                            ],
                        )
                    ]
                )
            )
            return {"choices": [{"message": {"content": json.dumps(fields)}}]}

    def fake(session, method, url, **kw):
        assert not session.trust_env and not kw["allow_redirects"]
        assert method == "POST" and url == "http://100.80.10.1:8080/v1/chat/completions"
        assert kw["headers"]["Authorization"] == "Bearer example"
        assert kw["json"]["stream"] is False
        assert kw["timeout"] == (6, 900)
        calls.append(kw["json"])
        return Response()

    monkeypatch.setattr("requests.Session.request", fake)
    assert generate({"title": "Sample"}, [quote], cfg, "example")["model"] == "demo"
    with pytest.raises(ValueError):
        request(dict(cfg, station="100.80.10.2"), "key")
    for invalid in [
        "100.128.0.1",
        "100.63.0.1",
        "192.168.1.2",
        "example.org",
        "100.80.10.1:8080",
    ]:
        with pytest.raises(ValueError):
            address(dict(cfg, station=invalid))


def test_ssh_address():
    cfg = dict(
        route="ssh",
        station="workstation",
        strata_port=8080,
        ssh_port=22,
        ssh_user="user",
    )
    assert address(cfg).endswith("/127.0.0.1:8080/v1")
    assert address(dict(cfg, station_bind=True)).endswith("/workstation:8080/v1")
    with pytest.raises(ValueError):
        address(dict(cfg, station="-V"))
