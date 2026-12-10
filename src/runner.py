#!/usr/bin/env python3
import argparse
import sys
from pathlib import Path

from qiskit import QuantumCircuit, transpile
from qiskit.circuit.library import HGate, SGate, TGate, XGate, YGate, ZGate
from qiskit_aer import AerSimulator
from qiskit_aer.noise import depolarizing_error, NoiseModel
from qiskit_aer.primitives import SamplerV2

from swapper.swap import apply_swap_assertion

# Map common CLI string inputs to Qiskit Gate objects
GATE_MAP = {
    "x": XGate(),
    "h": HGate(),
    "y": YGate(),
    "z": ZGate(),
    "s": SGate(),
    "t": TGate(),
}

simulation_options = ["IDEAL", "NOISY"]


def parse_prep_gate(gate_str: str):
    """
        Parses CLI gate inputs into a list of Qiskit Gate objects.
        Supports single gates ('x'), or comma-separated sequences ('x,h').
    """

    key = gate_str.strip().lower()

    # 1. Parse comma-separated sequences (e.g. 'x,h' or 'h,z,s')
    if "," in key:
        gate_list = []
        for token in key.split(","):
            t = token.strip()
            if t in GATE_MAP:
                gate_list.append(GATE_MAP[t])
            else:
                raise ValueError(f"Unknown gate '{t}' in sequence '{gate_str}'.")
        return gate_list

    # 2. Fallback to single gate lookup (e.g 'x')
    if key in GATE_MAP:
        return GATE_MAP[key]
    raise ValueError(
        f"Unsupported prep gate '{gate_str}'. Supported options: {list(GATE_MAP.keys())}"
    )

def get_circuit_counts(circuit: QuantumCircuit, simulator: AerSimulator, shots: int):
    transpiled_circuit = transpile(circuit, simulator)
    job = simulator.run(transpiled_circuit, shots=shots)
    return job.result().get_counts()

from collections import defaultdict
from qiskit import QuantumCircuit, transpile
from qiskit_aer import AerSimulator
from qiskit_aer.noise import NoiseModel, depolarizing_error


def build_auto_depolarizing_noise(circuit: QuantumCircuit, parameter = 0.1) -> NoiseModel:
    simulator = AerSimulator()
    transpiled_qc = transpile(circuit, simulator)

    # Automatically group gate names by qubit count
    gates_by_arity = defaultdict(set)
    non_gate_ops = {"barrier", "measure", "reset", "delay"}

    for inst in transpiled_qc.data:
        op_name = inst.operation.name
        if op_name not in non_gate_ops:
            gates_by_arity[inst.operation.num_qubits].add(op_name)

    noise_model = NoiseModel()

    # Apply 1-qubit depolarizing error to all 1-qubit gates found
    if 1 in gates_by_arity:
        err_1q = depolarizing_error(parameter, 1)
        noise_model.add_all_qubit_quantum_error(err_1q, list(gates_by_arity[1]))

    # Apply 2-qubit depolarizing error to all 2-qubit gates found
    if 2 in gates_by_arity:
        err_2q = depolarizing_error(parameter, 2)
        noise_model.add_all_qubit_quantum_error(err_2q, list(gates_by_arity[2]))

    return noise_model


def noisy_simulation(circuit: QuantumCircuit, shots: int):
    noisy_model = build_auto_depolarizing_noise(circuit=circuit, parameter=0.1)

    # Execute on AerSimulator with generated noise model
    noisy_simulator = AerSimulator(noise_model=noisy_model)

    return get_circuit_counts(circuit, noisy_simulator, shots)

def ideal_simulation(circuit: QuantumCircuit, shots: int):
    simulator = AerSimulator()
    return get_circuit_counts(circuit, simulator, shots)


def perform_simulation(circuit: QuantumCircuit, shots, option: str):
    if option.upper() == simulation_options[0]:
        # IDEAL simulation
        return ideal_simulation(circuit=circuit, shots=shots)
    else:
        # NOISY simulation
        return noisy_simulation(circuit=circuit, shots=shots)

def execute_runner(
    qasm_path: str,
    target_qubit: int = 0,
    prep_gate_str: str = "x",
    barrier_label: str = "ASSERT_POINT",
    shots: int = 1024,
    option: str = "IDEAL",
):
    if option.upper() not in simulation_options:
        print(f"Unsupported simulation option '{option}'.")
        sys.exit(1)

    path = Path(qasm_path)
    if not path.is_file():
        print(f"Error: File '{qasm_path}' not found.", file=sys.stderr)
        sys.exit(1)

    # 1. Parse raw OpenQASM file into Qiskit QuantumCircuit
    try:
        base_qc = QuantumCircuit.from_qasm_file(str(path))
    except Exception as e:
        print(f"Error loading QASM file '{qasm_path}': {e}", file=sys.stderr)
        sys.exit(1)

    # 2. Tag the single barrier in memory as 'ASSERT_POINT' (Option 2)
    barrier_found = False
    for inst in base_qc.data:
        if inst.operation.name == "barrier":
            # This line assigns "ASSERT_POINT" to the barrier's label attribute:
            inst.operation.label = barrier_label
            barrier_found = True
            break

    if not barrier_found:
        print(
            f"Error: No barrier instruction found in '{qasm_path}'.",
            file=sys.stderr,
        )
        sys.exit(1)

    # 3. Resolve target state preparation gate
    prep_gate = parse_prep_gate(prep_gate_str)

    # 4. Apply SWAP assertion logic
    try:
        asserted_qc = apply_swap_assertion(
            base_circuit=base_qc,
            target_qubit_idx=target_qubit,
            prep_gate=prep_gate,
            barrier_label=barrier_label,
        )
    except Exception as e:
        print(f"Assertion Error: {e}", file=sys.stderr)
        sys.exit(1)

    # 5. Transpile & execute on AerSimulator
    counts = perform_simulation(asserted_qc, shots, option)

    # simulator = AerSimulator()
    # compiled_qc = transpile(asserted_qc, simulator)
    # job = simulator.run(compiled_qc, shots=shots)
    # counts = job.result().get_counts()



    # 6. Parse bitstrings & isolate assert_c bit (0 = pass, 1 = fail)
    assert_passes = 0
    assert_fails = 0
    program_counts = {}

    for bitstring, count in counts.items():
        parts = bitstring.split(" ")
        if len(parts) > 1:
            assert_val = parts[0]
            main_val = " ".join(parts[1:])
        else:
            assert_val = bitstring[0]
            main_val = bitstring[1:]

        if assert_val == "0":
            assert_passes += count
        else:
            assert_fails += count

        program_counts[main_val] = program_counts.get(main_val, 0) + count

    error_rate = assert_fails / shots
    is_bug_flagged = error_rate > 0.05

    # 7. Output Terminal Report
    print("=" * 60)
    print(f"  QASSERT RUNNER REPORT: {path.name}")
    print("=" * 60)
    print(f"Target Qubit      : q[{target_qubit}]")

    # Display gate operation sequence performed to build the expected state
    if isinstance(prep_gate, list):
        for gate in prep_gate:
            print(f"Prep Gate         : {gate.name.upper()}")
    else:
        print(f"Prep Gate         : {prep_gate.name.upper()}")

    print(f"Tagged Barrier    : '{barrier_label}'")
    print(f"Total Shots       : {shots}")
    print(f"Simulation        : {option}")

    print("-" * 60)
    print(f"Assertion Passes  : {assert_passes} (assert_c == 0)")
    print(f"Assertion Fails   : {assert_fails} (assert_c == 1)")
    print(f"Error Rate (ER)   : {error_rate:.4f} ({error_rate * 100:.2f}%)")
    print("-" * 60)

    if is_bug_flagged:
        print(
            f"STATUS            : ❌ BUG DETECTED (ER {error_rate*100:.2f}% > 5% threshold)"
        )
    else:
        print(
            f"STATUS            : ✅ PASSED (ER {error_rate*100:.2f}% <= 5% noise threshold)"
        )

    print("-" * 60)
    print("Program Outputs (Filtered):")
    for bitstr, cnt in sorted(
        program_counts.items(), key=lambda x: x[1], reverse=True
    ):
        print(f"  {bitstr} : {cnt} shots ({cnt/shots*100:.1f}%)")
    print("=" * 60)


def main():
    parser = argparse.ArgumentParser(
        description="Execute a QASM file with a programmatically tagged SWAP assertion."
    )
    parser.add_argument(
        "file_path",
        type=str,
        help="Path to the .qasm file to execute",
    )
    parser.add_argument(
        "-q",
        "--target-qubit",
        type=int,
        default=0,
        help="Target qubit index to assert (default: 0)",
    )
    parser.add_argument(
        "-g",
        "--prep-gate",
        type=str,
        default="x",
        help="Preparation gate ('x', 'h', 'y', 'z') (default: 'x')",
    )
    parser.add_argument(
        "-b",
        "--barrier-label",
        type=str,
        default="ASSERT_POINT",
        help="Label assigned to the barrier in memory (default: 'ASSERT_POINT')",
    )
    parser.add_argument(
        "-s",
        "--shots",
        type=int,
        default=1024,
        help="Number of shots (default: 1024)",
    )

    parser.add_argument(
        "-o",
        "--option",
        type=str,
        default="ideal",
        help="Type of simulation to perform (Noisy or Ideal) (default: 'ideal')",
    )

    args = parser.parse_args()

    execute_runner(
        qasm_path=args.file_path,
        target_qubit=args.target_qubit,
        prep_gate_str=args.prep_gate,
        barrier_label=args.barrier_label,
        shots=args.shots,
        option=args.option.upper(),
    )


if __name__ == "__main__":
    main()