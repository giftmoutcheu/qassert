# QAssert

**Runtime assertions for debugging quantum programs, with Qiskit.**

`qassert` checks the state of a qubit *while a quantum program runs*, without destroying the computation. It inserts a SWAP-based assertion at a checkpoint, runs the program on IBM's Aer simulator, and reports whether the qubit was in the expected state.

> Research project, Scientific Research Course, IMT Atlantique (2026).  
> Author: Gift MOUTCHEU

---

## Why

Classical programs are debugged by pausing at a breakpoint and reading variables. Quantum programs cannot be debugged that way:

- **Measuring a qubit collapses its state**, which ends the computation.
- **The no-cloning theorem** forbids copying an unknown state to inspect the copy.

Runtime assertions bypass these constraints by swapping and testing the target state through an auxiliary *ancilla* qubit, allowing the main program to continue running.

## How it works

The program `P` is split at a checkpoint into `P1` and `P2`. To verify that the target qubit `Q_t` is in an expected state `|c⟩` after `P1`:

```text
          ┌────┐                          ┌────┐
   Q_t ───┤    ├──────────────X───────────┤    ├───
          │ P1 │              │           │ P2 │
          └────┘   ┌───┐      │   ┌────┐  └────┘ ┌─┐
   anc ────────────┤ G ├──────X───┤ G⁻¹├─────────┤M├══ assert_c
                   └───┘          └────┘         └─┘
```

1. **Prepare:** A gate or sequence `G` puts the ancilla in the expected state, `|c⟩ = G|0⟩`.
2. **Swap:** `SWAP(Q_t, anc)` (implemented via a standard 3-CNOT decomposition since `anc` holds an arbitrary prepared state `|c⟩`). `Q_t` now carries the clean state `|c⟩` into `P2`, while `anc` holds the tested state `|ψ⟩`.
3. **Uncompute:** `G⁻¹` is applied to `anc`. If `|ψ⟩ = |c⟩`, it returns to `|0⟩`.
4. **Measure:** `anc` is measured into the classical register `assert_c`. `0` means pass, `1` means a fault.

The program qubits are never measured by the assertion, and `P2` always continues with the expected state.

This approach builds on dynamic assertions (Liu, Byrd & Zhou, 2020) and SWAP-based precise assertions (Liu & Zhou, 2021).

## Repository layout

```text
qassert/
├── requirements.txt              # Frozen Python dependencies (Qiskit, Qiskit Aer)
└── src/
    ├── runner.py                 # CLI runner: loads QASM, tags barrier, simulates, and reports ER
    ├── swapper/
    │   └── swap.py               # apply_swap_assertion(): builds the Prepare-Swap-Uncompute-Measure circuit
    └── benchmarks/
        ├── clean/                # Original QASMBench programs (OpenQASM 2.0)
        ├── clean_asserted/       # Clean programs + a checkpoint barrier after P1
        └── faulty_asserted/      # Programs with an injected fault before the checkpoint
```

- **Checkpoint:** A `barrier` instruction placed right after `P1` in the `.qasm` file. `runner.py` tags it as `ASSERT_POINT` in memory when loading the file into a Qiskit `QuantumCircuit`.
- **Assertion:** `apply_swap_assertion` (in `src/qassert/swap.py`) splits the circuit at `ASSERT_POINT` into `P1` and `P2`, then appends one ancilla qubit (`ancilla_u`) and a classical register (`assert_c`).

## Installation

```bash
git clone [https://github.com/giftmoutcheu/qassert.git](https://github.com/giftmoutcheu/qassert.git)
cd qassert
python -m venv venv
source venv/bin/activate        # On Windows PowerShell: .\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Usage

Run `runner.py` from the `src/` directory by passing the path to an asserted `.qasm` benchmark file along with optional flags:

```bash
cd src
python runner.py <file_path> [options]
```

### CLI arguments

| Argument | Flag | Default | Description |
| :--- | :--- | :--- | :--- |
| `file_path` | *(positional)* | *(required)* | Path to the `.qasm` file (`clean_asserted` or `faulty_asserted`) |
| Target qubit | `-q`, `--target-qubit` | `0` | 0-based index of the qubit to assert |
| Prep gate(s) | `-g`, `--prep-gate` | `"x"` | Single gate or comma-separated gate sequence `G` (`x`, `h`, `y`, `z`, `s`, `t`) preparing `\|c⟩ = G\|0⟩` |
| Barrier label | `-b`, `--barrier-label` | `"ASSERT_POINT"` | Label assigned to the checkpoint barrier in memory |
| Shots | `-s`, `--shots` | `1024` | Number of circuit execution shots |
| Simulation mode | `-o`, `--option` | `"ideal"` | Execution mode: `ideal` (noiseless) or `noisy` (depolarizing noise) |

### Examples

1. **Assert a clean Grover circuit (`q[1]` in state `|+⟩`) under noisy simulation:**
   ```bash
   python runner.py benchmarks/clean_asserted/grover_n2_assert.qasm -q 1 -g h -o noisy
   ```

2. **Assert a faulty Deutsch circuit (`q[1]` in state `|-⟩ = H(X|0⟩)`) using a multi-gate sequence (`"x,h"`) under ideal simulation:**
   ```bash
   python runner.py benchmarks/faulty_asserted/deutsch_n2_faulty_assert.qasm -q 1 -g "x,h" -o ideal
   ```

3. **Run with a custom shot count:**
   ```bash
   python runner.py benchmarks/faulty_asserted/teleportation_faulty_assert.qasm -q 2 -g h -s 2048 -o noisy
   ```

### Simulation modes

- **Ideal (`-o ideal`):** Noiseless execution on Qiskit's `AerSimulator`.
- **Noisy (`-o noisy`):** Automatically inspects the transpiled circuit to group gates by arity (1-qubit vs. 2-qubit operations) and applies depolarizing error channels dynamically across all active gates.

### Error rate and verdict

Qiskit returns measurement outcomes as space-separated bitstrings (`"assert_c reg_main"`). `runner.py` isolates the leftmost bit (`assert_c`) and counts shots where it equals `1` as assertion failures:

```text
ER = N_incorrect / N_total
```

A program is flagged **FAIL** when `ER > α`, with `α = 5%` (`0.05`). Otherwise, it **PASSES**.

## Fault injection

Faults are injected into `P1` using three mutation operators:

| Fault | Example |
| :--- | :--- |
| Gate omission | Remove a Hadamard gate |
| Gate substitution | Replace a gate with a non-equivalent one (`X ↔ Z`, `H ↔ Y`) |
| Instruction misordering | Swap two adjacent non-commuting gates |

## Results

Evaluated across three programs from [QASMBench](https://github.com/pnnl/QASMBench) (`S = 1,024` shots, threshold `α = 5%`):

| Program | Injected fault | Clean, ideal | Clean, noisy | Faulty, ideal | Faulty, noisy |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Grover (2-qubit search) | `H → Y` on qubit 1 | PASS (0.0%) | PASS (0.0%) | FAIL (100.0%) | FAIL (93.7%) |
| Deutsch (n = 2) | `H` removed on qubit 1 | PASS (0.0%) | PASS (0.0%) | FAIL (50.3%) | FAIL (49.3%) |
| Quantum teleportation | `H` and `S` swapped on qubit 0 | PASS (0.0%) | PASS (0.0%) | FAIL (75.2%) | FAIL (73.6%) |

**No false positives** on clean programs, and **every injected fault detected** in both ideal and noisy simulation.

## Limitations

- Programs that already contain native `barrier` instructions can conflict with the checkpoint marker.
- Checkpoints are inserted manually on a single target qubit whose expected state must be known in advance.
- The 5% detection threshold is fixed regardless of circuit depth or hardware noise level.
- Evaluated in simulation only.

## Roadmap

- [ ] Run on a real quantum processor and measure the overhead of the ancilla qubit and `G` / `G⁻¹`
- [ ] Set checkpoints by line number or OpenQASM comment tags instead of a `barrier`
- [ ] Extend assertions to multi-qubit entangled states
- [ ] Compute noise thresholds dynamically based on circuit depth and gate error rates
- [ ] Insert assertions automatically from user specifications
- [ ] Analyze asymmetric errors introduced during state preparation (`G`) versus uncomputation (`G⁻¹`)

## References

1. Y. Huang and M. Martonosi. *Statistical assertions for validating patterns and finding bugs in quantum programs.* ISCA '19, ACM, 2019. [doi:10.1145/3307650.3322213](http://dx.doi.org/10.1145/3307650.3322213)
2. A. Li et al. *QASMBench: A Low-Level Quantum Benchmark Suite for NISQ Computers and Simulators.* IEEE Transactions on Quantum Engineering 2, 2021. [doi:10.1109/TQE.2021.3090321](https://doi.org/10.1109/TQE.2021.3090321)
3. J. Liu, G. T. Byrd and H. Zhou. *Quantum Circuits for Dynamic Runtime Assertions in Quantum Computation.* ASPLOS '20, ACM, 2020. [doi:10.1145/3373376.3378488](https://doi.org/10.1145/3373376.3378488)
4. J. Liu and H. Zhou. *Systematic Approaches for Precise and Approximate Quantum State Runtime Assertion.* IEEE HPCA, 2021.

## Author

**Gift MOUTCHEU**, engineering student at IMT Atlantique · [giftmoutcheu.dev](https://giftmoutcheu.dev) · [LinkedIn](https://www.linkedin.com/in/giftmoutcheu/)
