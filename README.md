# QAssert
 
**Runtime assertions for debugging quantum programs, with Qiskit.**
 
qassert checks the state of a qubit *while a quantum program runs*, without destroying the computation. It inserts a SWAP-based assertion at a checkpoint, runs the program on IBM's Aer simulator, and reports whether the qubit was in the expected state.
 
> Research project, Scientific Research Course, IMT Atlantique (2026).
> Author: Gift MOUTCHEU
 
---
 
## Why
 
Classical programs are debugged by pausing at a breakpoint and reading variables. Quantum programs can't be debugged that way:
 
- **Measuring a qubit collapses its state**, which ends the computation.
- **The no-cloning theorem** forbids copying an unknown state to inspect the copy.
 
Runtime assertions get around this by testing a state through an extra *ancilla* qubit, so the program keeps running.
 
## How it works
 
The program `P` is split at a checkpoint into `P1` and `P2`. To check that the target qubit `Qt` is in an expected state `|c⟩` after `P1`:
 
```
          ┌────┐                          ┌────┐
   Q_t ───┤    ├──────────────X───────────┤    ├───
          │ P1 │              │           │ P2 │
          └────┘   ┌───┐      │   ┌────┐  └────┘ ┌─┐
   anc ────────────┤ G ├──────X───┤ G⁻¹├─────────┤M├══ assert_c
                   └───┘          └────┘         └─┘
```
 
1. **Prepare:** gate sequence `G` puts the ancilla in the expected state, `|c⟩ = G|0⟩`.
2. **Swap:** `SWAP(Qt, anc)`. `Qt` now carries the clean `|c⟩` into `P2`; the ancilla holds the tested state `|ψ⟩`.
3. **Uncompute:** `G⁻¹` is applied to the ancilla. If `|ψ⟩ = |c⟩`, it returns to `|0⟩`.
4. **Measure:** the ancilla is measured into `assert_c`. `0` means pass, `1` means a fault.
 
The program qubits are never measured by the assertion, and `P2` always continues with the expected state.
 
The approach builds on dynamic assertions (Liu, Byrd & Zhou, 2020) and SWAP-based precise assertions (Liu & Zhou, 2021).
 
## Repository layout
 
```
qassert/
├── runner.py                 # loads OpenQASM files, tags the checkpoint, runs and scores them
├── swap.py                   # apply_swap_assertion(): builds the assertion circuit
└── benchmarks/
    ├── clean/                # original QASMBench programs (OpenQASM 2.0)
    ├── clean_asserted/       # same programs + a checkpoint barrier after P1
    └── faulty_asserted/      # programs with a fault injected before the checkpoint
```
 
- **Checkpoint:** a `barrier` instruction placed right after `P1` in the `.qasm` file. `runner.py` tags it as `ASSERT_POINT` when it loads the file into a Qiskit `QuantumCircuit`.
- **Assertion:** `apply_swap_assertion` (in `swap.py`) splits the circuit at `ASSERT_POINT` into `P1` and `P2`, then adds one ancilla qubit and a classical register `assert_c`.
 
## Installation
 
```bash
git clone https://github.com/giftmoutcheu/qassert.git
cd qassert
pip install qiskit qiskit-aer
```
 
## Usage
 
```bash
python runner.py
```
 
<!-- Adjust this section to match runner.py's actual arguments. -->
 
Each program variant runs for **1,024 shots** on the Aer simulator, in two modes:
 
- **Ideal:** noiseless simulation.
- **Noisy:** a noise model with 1-qubit and 2-qubit depolarising errors.
 
### Error rate and verdict
 
Qiskit returns results as space-separated bitstrings (`"assert_c reg_main"`). The leftmost bit is `assert_c`; shots where it equals `1` are counted as incorrect.
 
```
ER = N_incorrect / N_total
```
 
A program is flagged **FAIL** when `ER > α`, with `α = 5%`. Otherwise it **PASSES**.
 
## Fault injection
 
Faults are injected into `P1` in three ways:
 
| Fault | Example |
| --- | --- |
| Gate omission | Remove a Hadamard gate |
| Gate substitution | Replace a gate with a non-equivalent one (X ↔ Z, Y ↔ S) |
| Instruction misordering | Swap two adjacent non-commuting gates |
 
## Results
 
Three small programs from [QASMBench](https://github.com/pnnl/QASMBench), one fault each:
 
| Program | Injected fault | Clean, ideal | Clean, noisy | Faulty, ideal | Faulty, noisy |
| --- | --- | --- | --- | --- | --- |
| Grover (2-qubit search) | H → Y on qubit 1 | PASS (0.0%) | PASS (0.0%) | FAIL (100.0%) | FAIL (93.7%) |
| Deutsch (n = 2) | H removed on qubit 1 | PASS (0.0%) | PASS (0.0%) | FAIL (50.3%) | FAIL (49.3%) |
| Quantum teleportation | H and S swapped on qubit 0 | PASS (0.0%) | PASS (0.0%) | FAIL (75.2%) | FAIL (73.6%) |
 
**No false positives** on clean programs, and **every injected fault detected** in both ideal and noisy simulation.
 
## Limitations
 
- Programs that already contain `barrier` instructions conflict with the checkpoint marker.
- Checkpoints are inserted by hand, on one target qubit, whose expected state must be known.
- The 5% threshold is fixed, whatever the noise level.
- Tested in simulation only.
 
## Roadmap
 
- [ ] Run on a real quantum processor and measure the cost of the extra qubit and of `G` / `G⁻¹`
- [ ] Set checkpoints by line number instead of a `barrier`
- [ ] Extend assertions to multi-qubit entangled states
- [ ] Compute noise thresholds dynamically
- [ ] Insert assertions automatically from user specifications
- [ ] Study errors introduced by state preparation and uncomputation
 
## References
 
1. Y. Huang and M. Martonosi. *Statistical assertions for validating patterns and finding bugs in quantum programs.* ISCA '19, ACM, 2019. [doi:10.1145/3307650.3322213](http://dx.doi.org/10.1145/3307650.3322213)
2. A. Li et al. *QASMBench: A Low-Level Quantum Benchmark Suite for NISQ Computers and Simulators.* IEEE Transactions on Quantum Engineering 2, 2021. [doi:10.1109/TQE.2021.3090321](https://doi.org/10.1109/TQE.2021.3090321)
3. J. Liu, G. T. Byrd and H. Zhou. *Quantum Circuits for Dynamic Runtime Assertions in Quantum Computation.* ASPLOS '20, ACM, 2020. [doi:10.1145/3373376.3378488](https://doi.org/10.1145/3373376.3378488)
4. J. Liu and H. Zhou. *Systematic Approaches for Precise and Approximate Quantum State Runtime Assertion.* IEEE HPCA, 2021.
 
## Author
 
**Gift MOUTCHEU**, engineering student at IMT Atlantique · [giftmoutcheu.dev](https://giftmoutcheu.dev) · [LinkedIn](https://www.linkedin.com/in/giftmoutcheu/)
 
