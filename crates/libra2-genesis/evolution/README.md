# Genesis IX · continuous economic experiment

Two buyers can employ a maker for one order, combine compatible requirements, use a second provider, join a standing organization or keep work local. The economy remains open as organizations wind down. All quantities, factory effects and monetary units are synthetic. Run only in a disposable, private macOS study.

## Entry points

Use the repository's pinned Rust toolchain, an offline Cargo cache and a Python 3.12 virtual environment with PyNaCl and ecdsa. The operator checks also use OpenSSL, Swift and a local disposable Secure Enclave probe where available. The local model exercise expects an installed Ollama binary and the cached qwen3:0.6b model. Set OLLAMA_MODELS to the cache and OLLAMA_BIN to the executable. Replaying an existing study requires its original source and Python versions, recorded observations and native databases.

Run from the core checkout, in a shell with no prior study environment. Keep the study directory outside the source tree. Use a fresh path for each independent experiment.

```sh
export LIBRA2_PYTHON="$(command -v python3)"
export LIBRA2_STUDY_DIR="$(mktemp -d)"
ix=crates/libra2-genesis/evolution/launch
"$ix" build
"$ix" regression
"$ix" smoke
"$ix" demo
"$ix" security
"$ix" hosts
"$ix" evolve
"$ix" market
"$ix" performance
"$ix" project
"$ix" audit
"$ix" observatory
"$ix" stop
```

The launcher disables telemetry. Native experiments require a loopback network and seven local validators. Only one study operator should launch networks at a time. The performance command is a long serial campaign. Never restart a signed experiment as a new observation. Check the private active directory and outboxes after interruption. See [the recovery boundaries](SECURITY.md). The stop command requests shutdown of owned networks at driver checkpoints. The private workspace also supports release reporting and sealing. Leave secrets, databases, process logs, synthetic observations and reports in the private study directory.

## Implementation

* The Rust [transition](../../genesis-v2/src/lab/evolution.rs) validates the Genesis IX profile in the VM. The existing Move module applies the pinned profile changes. The [client](../src/bin/evolution.rs) builds, signs, submits, watches and audits the application. Earlier profiles have separate routes.
* The [driver](economy.py) presents current offers and injects failures. The [router](router.py) ranks immediate alternatives and compares expected member savings against quoted overhead. Formation requires independent member ballots and signatures. A favorable forecast gives no signing permission.
* [Principals](principal.py) run with private storage. [Network orchestration](network.py) runs signed direct, conventional replicated and native histories. Only native deployments use BFT. [Account reconstruction](account.py) and [independent goods replay](goods_projection.py) check the resulting claims. The latter reconstructs ownership and usage separately from production.
* [Goods](GOODS.md) covers the sheet solver, an independent verifier, control treatments, stock journal and disabled operator packages. The native profile binds whole sheets. The journal is a separate experiment with offcut reuse.
* [Strategy research](SCIENCE.md) describes candidate selection, held-out environments, paired comparisons and economic accounting. The numerical challenger is advisory. Research results cannot change the operational standby policy.
* [Performance](clocks.py) retains each scheduled attempt. [Measurement](measure.py) checks signed event counts, gas, locked capital, prices and elapsed time. [The matched study](MATCHED.md) compares identical singleton workloads under the two native profiles and their own direct controls. Neither sample supports production tail-latency qualification.
* The observatory embeds private replay data in a local HTML file. Keep its evidence files adjacent. Do not publish its exports.

The unit and conformance tests cover a bounded set of states. A valid run is evidence about that deployment and its explicit conditions. General autonomy, economic advantage and independently administered runtime qualification require separate tests.

### Local port check

With the study environment loaded, run the following check before starting a new timing series.

```sh
"$PY" -B "$Z/ports_test.py"
```

IX reserves all 21 peer listeners on loopback during genesis generation. The range 38000 through 47999 is separate from the study's service ports and below the default Darwin dynamic port range. The check builds a fresh deployment, verifies the three peer endpoints per node and binds all of them together. It does not launch a validator. A different process could still take a port after setup releases its listeners. Count such a startup as an unsuccessful attempt. Do not replace a registered trial.
