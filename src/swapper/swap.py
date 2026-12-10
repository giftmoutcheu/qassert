from qiskit import QuantumCircuit, QuantumRegister, ClassicalRegister
from qiskit.circuit import Gate, Instruction


def apply_swap_assertion(
    base_circuit: QuantumCircuit,
    target_qubit_idx: int,
    prep_gate,  # Can be a Qiskit Gate, Instruction, QuantumCircuit, or list of Gates
    barrier_label: str = "ASSERT_POINT",
) -> QuantumCircuit:
    """
    Inserts a SWAP-based assertion at the labeled barrier (`barrier_label`).

    Parameters:
      - base_circuit: The main QuantumCircuit containing `barrier(label=barrier_label)`
      - target_qubit_idx: Index of qubit Q to assert
      - prep_gate: Gate/subcircuit G such that G|0> = |c> (expected state)
      - barrier_label: Label of the barrier marking where P1 ends and P2 begins
    """
    # 0. Locate the single labeled barrier breakpoint
    try:
        breakpoint_idx = next(
            i for i, inst in enumerate(base_circuit.data)
            if inst.operation.name == "barrier"
            and inst.operation.label == barrier_label
        )
    except StopIteration:
        raise ValueError(
            f"No barrier with label '{barrier_label}' found in base_circuit."
        )

    # 1. Normalize prep_gate into a single Instruction object
    if isinstance(prep_gate, list):
        sub_qc = QuantumCircuit(1, name="prep_seq")
        for g in prep_gate:
            sub_qc.append(g, [0])
        prep_inst = sub_qc.to_instruction()
    elif isinstance(prep_gate, QuantumCircuit):
        prep_inst = prep_gate.to_instruction()
    elif isinstance(prep_gate, (Gate, Instruction)):
        prep_inst = prep_gate
    else:
        raise TypeError(f"Unsupported prep_gate type: {type(prep_gate)}")

    # 2. Setup registers (preserve base_circuit registers + add ancilla & assert_bit)
    ancilla = QuantumRegister(1, "anc")
    assert_bit = ClassicalRegister(1, "assert_c")
    all_registers = [*base_circuit.qregs, ancilla, *base_circuit.cregs, assert_bit]

    ancilla_q = ancilla[0]
    target_q = base_circuit.qubits[target_qubit_idx]

    # 3. Build Part P1 (Instructions before ASSERT_POINT)
    p1 = QuantumCircuit(*all_registers, name=f"{base_circuit.name}_asserted")
    for inst in base_circuit.data[:breakpoint_idx]:
        p1.append(inst.operation, inst.qubits, inst.clbits)

    # 4. Build SWAP Assertion
    assertion = QuantumCircuit(*all_registers)

    # (i) Prepare expected state |c> on Ancilla anc
    assertion.append(prep_inst, [ancilla_q])

    # (ii) SWAP target Q (|psi>) and anc (|c>)
    # Post-SWAP: target_q holds |c> (proceeds to P2 natively), ancilla_q holds |psi> (asserted)
    assertion.swap(target_q, ancilla_q)

    # (iii) Uncompute G^-1 on anc
    uncompute_gate = prep_inst.inverse()
    assertion.append(uncompute_gate, [ancilla_q])

    # (iv) Measure ancilla U into dedicated assertion classical bit
    assertion.measure(ancilla_q, assert_bit[0])

    # 5. Build Part P2 (Instructions after ASSERT_POINT)
    p2 = QuantumCircuit(*all_registers)
    for inst in base_circuit.data[breakpoint_idx + 1 :]:
        p2.append(inst.operation, inst.qubits, inst.clbits)

    # Assemble full circuit: P1 -> Assertion -> P2
    return p1.compose(assertion).compose(p2)