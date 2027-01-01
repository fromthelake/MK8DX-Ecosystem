"""Sending one run that is on the site already answers "synced", not a general failure, and sends nothing."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import livetrial_product_cli as cli

KEY = "ab" * 32


def test_a_run_that_was_sent_is_reported_as_synced(tmp_path, monkeypatch, capsys):
    class Outbox:
        def read(self, key):
            return {"entry": {"entryKey": key}, "state": {"state": "synced"}, "canonicalSubmission": {}}

    def no_network(*_args, **_kwargs):
        raise AssertionError("a sent run was sent again")

    monkeypatch.setattr(cli, "open_outbox", lambda *_args: Outbox())
    monkeypatch.setattr(cli, "LiveTrialHttpsExecutor", no_network)
    environment = {"LOCALAPPDATA": str(tmp_path), "MK8DX_LIVETRIAL_HOME": str(tmp_path)}
    assert cli.main(["sync", "--entry-key", KEY], environment) == 0
    assert json.loads(capsys.readouterr().out) == {"entryKey": KEY, "state": "synced"}
