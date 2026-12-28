import pytest

from chainpit.prepare import _sui_metrics


def test_sui_validator_binds_metrics_dynamically(tmp_path):
    network = tmp_path / "network.yaml"
    original = '    metrics-address: "127.0.0.1:40287"\n    admin-interface-port: 40288\n'
    network.write_text(original)
    _sui_metrics(network)
    assert network.read_text() == original.replace(":40287", ":0")


def test_sui_unrecognized_network_stays_intact(tmp_path):
    network = tmp_path / "network.yaml"
    network.write_text("validators: []\n")
    with pytest.raises(ValueError, match="validator metrics"):
        _sui_metrics(network)
    assert network.read_text() == "validators: []\n"
