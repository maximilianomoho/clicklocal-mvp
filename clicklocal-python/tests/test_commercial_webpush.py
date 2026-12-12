import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import commercial_push_notifications as commercial


VALID = {
    "endpoint": "https://fcm.googleapis.com/subscription-1",
    "keys": {"p256dh": "x" * 20, "auth": "a" * 8},
}


class FakeQuery:
    def __init__(self, database, table):
        self.database = database
        self.table = table
        self.filters = []
        self.payload = None

    def select(self, *_fields, **_options): return self
    def eq(self, field, value): self.filters.append((field, value)); return self
    def gte(self, *_args): return self
    def lt(self, *_args): return self
    def upsert(self, payload, **_kwargs): self.payload = payload; return self
    def insert(self, payload): self.payload = payload; return self
    def update(self, payload): self.payload = payload; return self

    def execute(self):
        if self.table == commercial.TABLA_SUSCRIPCIONES_COMERCIO and self.payload:
            if "endpoint" in self.payload:
                for row in self.database.subscriptions:
                    if row["endpoint"] == self.payload["endpoint"]:
                        raise RuntimeError("duplicate endpoint")
                self.database.subscriptions.append(self.payload)
            elif "activo" in self.payload:
                commerce = dict(self.filters).get("comercio_id")
                endpoint = dict(self.filters).get("endpoint")
                for row in self.database.subscriptions:
                    if row.get("comercio_id") == commerce and row.get("endpoint") == endpoint:
                        row.update(self.payload)
        if self.table == commercial.TABLA_EVENTOS_COMERCIO and self.payload:
            key = self.payload["dedupe_key"]
            if key in self.database.event_keys:
                raise RuntimeError("duplicate key")
            self.database.event_keys.add(key)
        if self.table == "eventos_analytics":
            commerce = dict(self.filters).get("comercio_id")
            return SimpleNamespace(data=[], count={"commerce-a": 2, "commerce-b": 1}.get(commerce, 0))
        if self.table == commercial.TABLA_SUSCRIPCIONES_COMERCIO:
            commerce = dict(self.filters).get("comercio_id")
            active = dict(self.filters).get("activo")
            rows = [row for row in self.database.subscriptions
                    if (commerce is None or row.get("comercio_id") == commerce)
                    and (active is None or row.get("activo", True) == active)]
            return SimpleNamespace(data=rows)
        return SimpleNamespace(data=[])


class FakeDatabase:
    def __init__(self):
        self.event_keys = set()
        self.subscriptions = [{
            "id": "s1", "endpoint": VALID["endpoint"],
            "p256dh": "x" * 20, "auth": "a" * 8,
            "comercio_id": "commerce-a", "activo": True,
        }, {
            "id": "s2", "endpoint": "https://web.push.apple.com/subscription-2",
            "p256dh": "y" * 20, "auth": "b" * 8,
            "comercio_id": "commerce-b", "activo": True,
        }]

    def table(self, name): return FakeQuery(self, name)


def test_global_switch_is_disabled_by_default(monkeypatch):
    monkeypatch.delenv("CLICKLOCAL_COMMERCIAL_WEBPUSH_ENABLED", raising=False)
    assert commercial.comercial_webpush_habilitado() is False


def test_subscription_validation_rejects_non_https():
    invalid = {**VALID, "endpoint": "http://push.example.test/subscription-1"}
    assert commercial.validar_suscripcion(invalid) is None
    assert commercial._validar_suscripcion_comercial({
        "endpoint": "https://localhost:8443/push", "keys": VALID["keys"]
    }) is None
    assert commercial._validar_suscripcion_comercial(VALID) is not None


def test_message_contains_daily_counter():
    message = commercial.mensaje_apertura_externa(7)
    assert message["title"] == "¡ClickLocal te acercó un cliente!"
    assert "Hoy: 7 aperturas." in message["body"]


def test_pem_vapid_key_is_converted_for_installed_pywebpush():
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    private = ec.generate_private_key(ec.SECP256R1())
    pem = private.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode("ascii")
    converted = commercial._clave_privada_compatible({"private_key": pem})
    assert converted.__class__.__name__.startswith("Vapid")


def test_deduplication_window_is_two_seconds():
    from datetime import datetime, timedelta, timezone
    ahora = datetime(2026, 12, 11, 12, 0, 0, tzinfo=timezone.utc)
    assert commercial._clave_deduplicacion("commerce-a", "visitor-a", ahora) == commercial._clave_deduplicacion(
        "commerce-a", "visitor-a", ahora + timedelta(seconds=1)
    )
    assert commercial._clave_deduplicacion("commerce-a", "visitor-a", ahora) != commercial._clave_deduplicacion(
        "commerce-a", "visitor-a", ahora + timedelta(seconds=2)
    )


def test_event_is_deduplicated_and_push_isolated_between_commerces(monkeypatch):
    monkeypatch.setenv("CLICKLOCAL_COMMERCIAL_WEBPUSH_ENABLED", "1")
    monkeypatch.setattr(commercial, "configuracion_vapid", lambda: {
        "public_key": "public", "private_key": "private", "subject": "mailto:test@example.test",
    })
    sent = []
    def fake_webpush(subscription_info, data, vapid_private_key, vapid_claims, timeout, requests_session):
        sent.append({
            "subscription_info": subscription_info,
            "timeout": timeout,
            "requests_session": requests_session,
        })
    monkeypatch.setitem(sys.modules, "pywebpush", SimpleNamespace(webpush=fake_webpush))
    database = FakeDatabase()
    first = commercial.notificar_apertura_tienda_externa(database, "commerce-a", "visitor-a")
    second = commercial.notificar_apertura_tienda_externa(database, "commerce-a", "visitor-a")
    assert first["enviadas"] == 1
    assert first["aperturas_hoy"] == 2
    assert second["estado"] == "duplicado_o_no_registrado"
    other = commercial.notificar_apertura_tienda_externa(database, "commerce-b", "visitor-b")
    assert other["enviadas"] == 1
    assert len(sent) == 2
    assert all(item["timeout"] == commercial.TIMEOUT_PUSH_SEGUNDOS for item in sent)
    assert all(isinstance(item["requests_session"], commercial._SesionPushSinRedirecciones) for item in sent)
    assert sent[0]["subscription_info"]["endpoint"] == VALID["endpoint"]
    assert sent[1]["subscription_info"]["endpoint"].startswith("https://web.push.apple.com/")



def test_deactivation_is_scoped_to_commerce():
    database = FakeDatabase()
    commercial.desactivar_suscripcion_comercial(database, "commerce-a", VALID["endpoint"])
    assert database.subscriptions[0]["activo"] is False
    assert database.subscriptions[1]["activo"] is True
