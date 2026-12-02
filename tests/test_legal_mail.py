from src.legal_mail import MatterIntake, follow_up_needed


def test_deadline_follow_up_decision():
    matter = MatterIntake("M-1", "person@example.com", "2026-09-13", "signed.pdf")
    assert follow_up_needed(matter, "2026-09-13") is True
    assert follow_up_needed(matter, "2026-09-12") is False


def test_capability_urls_have_one_version_prefix(monkeypatch):
    import io
    import json
    from src.legal_mail import InfraiClient

    requests = []

    def open_request(request, timeout):
        requests.append(request)
        response = io.BytesIO(json.dumps({"ok": True, "data": {}}).encode())
        response.status = 200
        return response

    monkeypatch.setattr("src.legal_mail.urlopen", open_request)
    client = InfraiClient("test-key")
    client.add_domain("example.com")
    client.upsert_record("zone-test", "TXT", "@", "test")
    client.verify_domain("example.com")
    assert [(req.method, req.full_url) for req in requests] == [
        ("POST", "https://api.infrai.cc/v1/dns/domain/add"),
        ("PUT", "https://api.infrai.cc/v1/dns/record/upsert"),
        ("POST", "https://api.infrai.cc/v1/email/domain/verify"),
    ]


def test_onboarding_uses_provider_records_and_verify_status():
    from src.legal_mail import deliver_signed_document

    class Client:
        def __init__(self):
            self.calls = []

        def verify_domain(self, domain):
            self.calls.append(('verify', domain))
            return {'data': {'status': 'pending', 'dns_records': [
                {'type': 'MX', 'name': 'send', 'value': 'provider.example', 'priority': 10},
                {'record_type': 'TXT', 'name': 'selector._domainkey', 'content': 'provider-key'},
            ]}}

        def add_domain(self, domain):
            self.calls.append(('add', domain))
            return {'data': {'zone_id': 'zone', 'status': 'pending',
                             'nameservers': ['ns.provider.example']}}

        def upsert_record(self, *args, **kwargs):
            self.calls.append(('record', args, kwargs))

    client = Client()
    result = deliver_signed_document(
        MatterIntake('M', 'recipient@example.com', '2026-01-01', 'signed.pdf'),
        'owned.example', client)
    assert result['verification_status'] == 'pending'
    assert result['nameservers'] == ['ns.provider.example']
    assert result['registrar_action']
    assert client.calls == [
        ('verify', 'owned.example'), ('add', 'owned.example'),
        ('record', ('zone', 'MX', 'send', 'provider.example'), {'ttl': 300, 'priority': 10}),
        ('record', ('zone', 'TXT', 'selector._domainkey', 'provider-key'), {'ttl': 300, 'priority': None}),
        ('verify', 'owned.example'),
    ]


def test_demo_uses_configured_domain_and_recipient(monkeypatch, capsys):
    from src import legal_mail
    monkeypatch.setenv('INFRAI_API_KEY', 'test-key')
    monkeypatch.setenv('INFRAI_DEMO_DOMAIN', 'owned.example')
    monkeypatch.setenv('INFRAI_DEMO_RECIPIENT', 'chosen@example.com')

    def deliver(matter, domain, client):
        assert domain == 'owned.example'
        assert matter.client_email == 'chosen@example.com'
        return {'verification_status': 'pending'}

    monkeypatch.setattr(legal_mail, 'deliver_signed_document', deliver)
    legal_mail.main()
    assert 'pending' in capsys.readouterr().out
