from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_license_is_mit():
    license_text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert license_text.startswith("MIT License")
    assert "Permission is hereby granted, free of charge" in license_text


def test_readme_marks_the_project_as_a_reference_demo_and_covers_the_runbook():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    lowered = readme.lower()
    assert "reference demo" in lowered
    for heading in (
        "design decisions",
        "token lifetimes",
        "security notes",
        "onboarding",
        "offboarding",
        "secret rotation",
        "pre token generation",
    ):
        assert heading in lowered
    assert "```mermaid" not in readme
    for name in (
        "architecture",
        "client-credentials-sequence",
        "pkce-sequence",
    ):
        png = ROOT / "docs" / "diagrams" / f"{name}.png"
        source = ROOT / "docs" / "diagrams" / f"{name}.drawio"
        assert png.is_file()
        assert source.is_file()
        assert f"docs/diagrams/{name}.png" in readme
        assert f"docs/diagrams/{name}.drawio" in readme
        diagram = source.read_text(encoding="utf-8")
        assert "mxgraph.aws4.resourceIcon" in diagram
    assert "PublishSecretsInAWSSecretsManager" in readme
    assert "https://docs.aws.amazon.com/cognito/latest/developerguide/token-endpoint.html" in readme
    assert "https://docs.aws.amazon.com/apigateway/latest/developerguide/apigateway-control-access-aws-waf.html" in readme
