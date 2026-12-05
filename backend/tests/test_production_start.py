import pytest

from scripts.start_api import runtime_options


BASE = {"DATABASE_URL": "postgresql://fixture.invalid/test", "OPENAI_API_KEY": "test-only",
        "API_PROXY_SECRET": "test-only", "RENDER_EXTERNAL_HOSTNAME": "fixture-api.onrender.com"}


def test_render_host_and_port_are_derived_without_wildcards():
    port, hosts = runtime_options(BASE | {"PORT": "12345"})
    assert port == 12345
    assert hosts.split(",") == ["fixture-api.onrender.com", "localhost", "127.0.0.1", "[::1]"]


def test_explicit_hosts_override_render_and_default_port_is_10000():
    port, hosts = runtime_options(BASE | {"API_ALLOWED_HOSTS": "api.example.org,localhost"})
    assert port == 10000
    assert hosts.split(",").count("localhost") == 1
    assert "fixture-api.onrender.com" not in hosts


@pytest.mark.parametrize("key", ["DATABASE_URL", "OPENAI_API_KEY", "API_PROXY_SECRET", "RENDER_EXTERNAL_HOSTNAME"])
def test_missing_production_configuration_fails_without_exposing_values(key):
    with pytest.raises(ValueError):
        runtime_options(BASE | {key: ""})


@pytest.mark.parametrize("port", ["abc", "0", "65536"])
def test_invalid_port_is_rejected(port):
    with pytest.raises(ValueError): runtime_options(BASE | {"PORT": port})


@pytest.mark.parametrize("hosts", ["*", "https://api.example.org", "api.example.org/", "api.example.org,"])
def test_invalid_or_wildcard_hosts_are_rejected(hosts):
    with pytest.raises(ValueError): runtime_options(BASE | {"API_ALLOWED_HOSTS": hosts})
