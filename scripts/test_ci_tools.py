# Copyright (c) 2026 Libra2 Contributors
# SPDX-License-Identifier: Apache-2.0

"""Exercise both Docker launchers without contacting a registry or a network."""

import importlib
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1] / "crates"
TAG = "a" * 40
IMAGE = "libra2-core/tools:" + TAG


def load(path, module):
    # The two standalone Poetry projects each have their own common module.
    deps = {name: Mock() for name in [
        "requests", "libra2_sdk", "libra2_sdk.async_client", "libra2_sdk.account_address",
    ]}
    with patch.dict(sys.modules, deps), patch.object(sys, "path", [str(ROOT / path), *sys.path]):
        return importlib.import_module(module)


cli = load("libra2/e2e", "test_helpers")
base = load("libra2/e2e", "local_testnet")
faucet = load("libra2-faucet/integration-tests", "local_testnet")


@patch.dict(os.environ, LIBRA2_LOCAL_TOOLS_IMAGE=IMAGE)
class ImageSelection(unittest.TestCase):
    def test_candidate_is_inspected_without_pulling(self):
        helper = cli.RunHelper(".", "libra2-core", TAG, None, cli.Network.TESTNET)
        with patch.object(cli, "subprocess") as docker:
            helper.prepare_cli()
            self.assertEqual(docker.run.call_args.args[0], ["docker", "image", "inspect", IMAGE])
            docker.check_output.assert_not_called()
            docker.run.side_effect = subprocess.CalledProcessError(1, "docker")
            with self.assertRaises(subprocess.CalledProcessError):
                helper.prepare_cli()

    def test_mismatch_stops_before_docker(self):
        with patch.object(cli, "subprocess") as docker:
            with self.assertRaises(RuntimeError):
                cli.RunHelper(".", "libra2-core", "other", None, cli.Network.DEVNET).prepare_cli()
            self.assertFalse(docker.mock_calls)
        with patch.object(faucet, "subprocess") as docker:
            with self.assertRaises(RuntimeError):
                faucet.run_node(faucet.CustomNetwork("other"), "libra2-core", "/tmp")
            self.assertFalse(docker.mock_calls)

    def test_custom_faucet_uses_local_candidate(self):
        with patch.object(faucet, "subprocess") as docker:
            faucet.run_node(faucet.CustomNetwork(TAG), "libra2-core", "/tmp")
            cmd = docker.check_output.call_args.args[0]
            self.assertEqual(cmd[cmd.index("--pull") + 1], "never")
            self.assertEqual(cmd[cmd.index(IMAGE) + 1], "libra2")

    def test_networks_always_use_the_published_baseline(self):
        for network in base.Network:
            with self.subTest(network=network), patch.object(base, "subprocess") as docker:
                base.run_node(network, "registry.example/release")
                cmd = docker.run.call_args.args[0]
                self.assertEqual(cmd[cmd.index("--pull") + 1], "always")
                tag = f"registry.example/release/tools:{network}"
                self.assertEqual(cmd[cmd.index(tag) + 1], "libra2")
                self.assertNotIn(IMAGE, cmd)

    def test_registry_mode_is_preserved(self):
        del os.environ["LIBRA2_LOCAL_TOOLS_IMAGE"]
        with patch.object(cli, "subprocess") as docker:
            cli.RunHelper(".", "registry.example", TAG, None, cli.Network.DEVNET).prepare_cli()
            docker.check_output.assert_called_once_with(["docker", "pull", "registry.example/tools:" + TAG])


if __name__ == "__main__":
    unittest.main()
