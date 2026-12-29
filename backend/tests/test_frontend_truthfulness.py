from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_dashboard_does_not_describe_implemented_sla_estimator_as_placeholder():
    app_js = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    translations = (ROOT / "frontend" / "translations.js").read_text(encoding="utf-8")
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")

    stale_claims = (
        "This starter implementation shows SLA configuration and watchlist placeholders.",
        "या सुरुवातीच्या आवृत्तीत SLA आणि निरीक्षण यादीचे नमुने आहेत.",
        "इस शुरुआती संस्करण में SLA और निगरानी सूची के नमूने हैं।",
    )
    for claim in stale_claims:
        assert claim not in app_js

    accurate_claim = "SLA risk is estimated from the supplied grievance history and configured department deadlines."
    assert accurate_claim in app_js
    assert accurate_claim in html
    assert accurate_claim in translations
    assert "Citizen email status updates are sent only when Brevo is configured" in html
    assert "Notifications and webhooks are simulated. No real contact is made." not in app_js
    assert "Department notifications are mock records; verified citizen status emails use Brevo when configured." in app_js
    assert "Department webhooks use the configured mock / retry queue" in html
