import json

import analytics

KEY = "phc_ownproject1234567890"
HOST = "https://us.i.posthog.com"


class Recorder:
    def __init__(self) -> None:
        self.sent: list[tuple[str, dict]] = []

    def __call__(self, request, timeout):  # noqa: ANN001
        self.sent.append((request.full_url, json.loads(request.data)))
        return self

    def __enter__(self):  # noqa: ANN204
        return self

    def __exit__(self, *_args) -> None:
        pass


def configured(recorder: Recorder) -> analytics.Analytics:
    client = analytics.Analytics(opener=recorder)
    client.configure(True, HOST, KEY, "anon")
    return client


def test_off_by_default_sends_nothing() -> None:
    recorder = Recorder()
    client = analytics.Analytics(opener=recorder)
    client.capture("app_started", {"version": "3.0.0", "os": "windows"})
    client.flush()
    assert recorder.sent == [] and not client.enabled


def test_only_listed_events_and_their_declared_properties_go() -> None:
    recorder = Recorder()
    client = configured(recorder)
    client.capture("chat_message", {"text": "hello"})
    client.capture("answer_finished", {"billing": "local", "latency_ms": 900, "prompt": "what is my bank pin",
                                       "tokens_in": -3})
    client.flush()
    url, body = recorder.sent[0]
    assert url == f"{HOST}/batch/" and body["api_key"] == KEY
    assert [(item["event"], item["properties"]) for item in body["batch"]] == [
        ("answer_finished", {"billing": "local", "latency_ms": 900})]
    assert body["batch"][0]["distinct_id"] == "anon"


def test_private_looking_values_are_dropped() -> None:
    for value in ("kai@example.com", "192.168.1.20", "aa:bb:cc:dd:ee:ff", "C:\\Users\\kai\\Desktop", "/home/kai",
                  "sk-ant-api03-abcdefgh", "eyJhbGciOi.eyJzdWIiOi.c2lnbmF0dXJl", "Bearer abc.def", "x" * 201,
                  "kais-laptop.local"):
        assert analytics.redact({"value": value}) == {}, value
    assert analytics.redact({"os": "windows", "count": 3, "items": [1, 2]}) == {"os": "windows", "count": 3}


def test_only_the_owners_own_project_is_accepted() -> None:
    assert analytics.destination_problem(HOST, KEY) is None
    assert analytics.destination_problem("http://localhost:8000", KEY) is None
    assert analytics.destination_problem("https://34.231.106.201.sslip.io", KEY)  # OpenJarvis's collector
    assert analytics.destination_problem("http://posthog.example.com", KEY)
    assert analytics.destination_problem(HOST, "not-a-key")
    client = analytics.Analytics(opener=Recorder())
    client.configure(True, "https://34.231.106.201.sslip.io", KEY, "anon")
    assert not client.enabled


def test_turning_off_drops_what_was_queued() -> None:
    recorder = Recorder()
    client = configured(recorder)
    client.capture("doctor_run", {"failed": 0, "warned": 1})
    client.configure(False, HOST, KEY, "anon")
    client.flush()
    assert recorder.sent == []


def test_a_failed_send_never_raises() -> None:
    def broken(*_args, **_kwargs):  # noqa: ANN202
        raise OSError("offline")
    client = analytics.Analytics(opener=broken)
    client.configure(True, HOST, KEY, "anon")
    client.capture("doctor_run", {"failed": 1, "warned": 0})
    client.flush()


def settings_app(settings: dict):  # noqa: ANN201
    import sys
    import types
    try:
        import tkinter  # noqa: F401
    except ImportError:
        sys.modules["tkinter"] = types.SimpleNamespace(Tk=object, TclError=Exception)
    import dashboard

    app = types.SimpleNamespace(settings=settings, analytics=analytics.Analytics(opener=Recorder()))
    app._save_setting = lambda key, value: settings.__setitem__(key, value)
    app._update = lambda **_changes: None
    for name in ("_analytics_state", "_configure_analytics", "_act_analytics"):
        setattr(app, name, getattr(dashboard.AlfredApp, name).__get__(app))
    return app


def test_settings_switch_turns_it_on_keeps_the_key_and_turns_it_off() -> None:
    settings: dict = {}
    app = settings_app(settings)
    assert app._analytics_state() == {"enabled": False, "host": "", "has_key": False}
    assert app._act_analytics({"enabled": True, "host": "https://34.231.106.201.sslip.io", "key": KEY})["ok"] is False
    assert not app.analytics.enabled and "analytics" not in settings
    assert app._act_analytics({"enabled": True, "host": HOST, "key": KEY}) == {"ok": True}
    assert app.analytics.enabled and len(settings["analytics"]["id"]) == 32
    assert app._act_analytics({"enabled": False, "host": HOST, "key": ""}) == {"ok": True}
    assert not app.analytics.enabled and settings["analytics"]["key"] == KEY  # blank keeps the saved key
    assert app._analytics_state() == {"enabled": False, "host": HOST, "has_key": True}
