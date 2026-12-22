"""Intermediate RMS steady-state electrical network solver for single-phase and three-phase graphs."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Mapping, Optional

import numpy as np

from veyra_forge.configuration.schemas import SolverSectionConfig
from veyra_forge.core.interfaces import ElectricalSolverError
from veyra_forge.electrical.loads import (
    ElectricalLoadDemand,
    LoadModelType,
    TerminalElectricalCondition,
    evaluate_current_at_voltage,
)
from veyra_forge.electrical.power import (
    PowerSummary,
    aggregate_phase_powers,
    compute_cable_power_loss,
)
from veyra_forge.electrical.supply import EffectiveSupplyState, SupplyConfig
from veyra_forge.infrastructure.graph import SolverTopologyView


@dataclass(frozen=True)
class ElectricalSolveResult:
    terminal_conditions_by_appliance: dict[str, TerminalElectricalCondition]
    node_voltages: dict[str, dict[str, float]]
    node_energized: dict[str, bool]
    edge_currents: dict[str, dict[str, float]]
    edge_voltage_drops: dict[str, dict[str, float]]
    edge_power_losses_w: dict[str, float]
    supply_currents_a: dict[str, float]
    supply_power: PowerSummary
    iterations_used: int
    converged: bool


class ElectricalSolver:
    """Iterative nodal RMS steady-state solver handling radial and meshed single/3-phase networks."""

    def __init__(self, config: SolverSectionConfig) -> None:
        self.config = config
        self._inject_failure_on_tick: Optional[int] = None

    def set_injected_failure_tick(self, tick: Optional[int]) -> None:
        """Testing hook to simulate a solver convergence failure on a specific tick."""
        self._inject_failure_on_tick = tick

    def solve(
        self,
        topology: SolverTopologyView,
        supply_config: SupplyConfig,
        supply_state: EffectiveSupplyState,
        load_demands: list[ElectricalLoadDemand],
        active_circuit_faults: list[Any],
        tick: int = 0,
    ) -> ElectricalSolveResult:
        if self._inject_failure_on_tick is not None and tick == self._inject_failure_on_tick:
            raise ElectricalSolverError(
                f"Injected solver failure at tick {tick}",
                component_id="electrical_solver",
                tick=tick,
            )

        # Index circuit faults by target UUID
        faults_by_target: dict[str, list[Any]] = {}
        for fctx in active_circuit_faults:
            faults_by_target.setdefault(fctx.target_uuid, []).append(fctx)
            # Also allow node/edge lookup if circuit fault specifies node_uuid/edge_uuid in parameters
            for extra_key in ("node_uuid", "edge_uuid"):
                extra_uid = fctx.parameters.get(extra_key)
                if extra_uid:
                    faults_by_target.setdefault(extra_uid, []).append(fctx)

        # Index appliance demands by terminal node
        demands_by_node: dict[str, list[ElectricalLoadDemand]] = {}
        for d in load_demands:
            demands_by_node.setdefault(d.terminal_node_uuid, []).append(d)

        node_voltages: dict[str, dict[str, float]] = {
            uid: {} for uid in topology.ordered_node_uuids
        }
        node_energized: dict[str, bool] = {
            uid: False for uid in topology.ordered_node_uuids
        }
        edge_currents: dict[str, dict[str, float]] = {
            uid: {} for uid in topology.all_connections
        }
        edge_drops: dict[str, dict[str, float]] = {
            uid: {} for uid in topology.all_connections
        }
        edge_losses: dict[str, float] = {uid: 0.0 for uid in topology.all_connections}

        supply_currents: dict[str, float] = {
            p: 0.0 for p in supply_config.active_phases()
        }
        supply_p_by_phase: dict[str, float] = {
            p: 0.0 for p in supply_config.active_phases()
        }
        supply_q_by_phase: dict[str, float] = {
            p: 0.0 for p in supply_config.active_phases()
        }

        max_iters_used = 1
        r_src = max(1e-6, supply_config.source_resistance_ohm)
        x_src = max(0.0, supply_config.source_reactance_ohm)
        z_src = math.hypot(r_src, x_src)

        # Solve each active phase independently
        for phase in supply_config.active_phases():
            reachable = topology.reachable_nodes_by_phase.get(phase, frozenset())
            v_source = supply_state.phase_voltages_v.get(phase, 0.0)
            is_sup_en = supply_state.phase_energized.get(phase, False) and v_source > 1e-6

            if not is_sup_en or not reachable:
                for uid in topology.ordered_node_uuids:
                    if phase in topology.nodes[uid].phase_config.active_phases():
                        node_voltages[uid][phase] = 0.0
                continue

            phase_nodes = [u for u in topology.ordered_node_uuids if u in reachable]
            idx_of = {u: i for i, u in enumerate(phase_nodes)}
            n = len(phase_nodes)

            # Collect conducting edges carrying this phase
            phase_edges: list[tuple[str, int, int, float]] = []
            for e_uid, conn in topology.conducting_connections.items():
                if phase not in conn.phase_mapping:
                    continue
                if conn.from_node_uuid in idx_of and conn.to_node_uuid in idx_of:
                    eff_r, eff_x = conn.effective_impedance(
                        faults_by_target.get(e_uid, [])
                    )
                    eff_z = max(1e-6, math.hypot(eff_r, eff_x))
                    phase_edges.append(
                        (e_uid, idx_of[conn.from_node_uuid], idx_of[conn.to_node_uuid], eff_z)
                    )

            # Shunt fault conductances on nodes for this phase
            shunt_g_by_idx: dict[int, float] = {}
            for uid, i in idx_of.items():
                for fctx in faults_by_target.get(uid, []):
                    f_phases = fctx.parameters.get("phases") or [phase]
                    if phase not in f_phases:
                        continue
                    if fctx.fault_type == "short_circuit":
                        r_fault = max(
                            1e-3, float(fctx.parameters.get("fault_resistance_ohm", 0.1))
                        )
                        shunt_g_by_idx[i] = shunt_g_by_idx.get(i, 0.0) + (1.0 / r_fault)
                    elif fctx.fault_type == "sustained_overload_shunt":
                        if "shunt_resistance_ohm" in fctx.parameters:
                            r_sh = max(
                                1e-2, float(fctx.parameters["shunt_resistance_ohm"])
                            )
                            shunt_g_by_idx[i] = shunt_g_by_idx.get(i, 0.0) + (1.0 / r_sh)
                        elif "shunt_power_w" in fctx.parameters and v_source > 1.0:
                            p_sh = max(0.0, float(fctx.parameters["shunt_power_w"]))
                            if p_sh > 0.0:
                                r_sh = (v_source * v_source) / p_sh
                                shunt_g_by_idx[i] = shunt_g_by_idx.get(i, 0.0) + (
                                    1.0 / r_sh
                                )

            # Iterative nodal voltage solve: G * V = I_source - I_nonlinear
            v_vec = np.full(n, v_source, dtype=np.float64)
            converged = False
            iters = 0
            max_res = 0.0

            for it in range(1, self.config.max_iterations + 1):
                iters = it
                g_mat = np.zeros((n, n), dtype=np.float64)
                rhs = np.zeros(n, dtype=np.float64)

                # Source Thevenin injection at supply nodes
                g_src = 1.0 / z_src
                for sup_uid in topology.supply_node_uuids:
                    if sup_uid in idx_of:
                        si = idx_of[sup_uid]
                        g_mat[si, si] += g_src
                        rhs[si] += v_source * g_src

                # Branch conductances
                for _e_uid, i_from, i_to, eff_z in phase_edges:
                    g_edge = 1.0 / eff_z
                    g_mat[i_from, i_from] += g_edge
                    g_mat[i_to, i_to] += g_edge
                    g_mat[i_from, i_to] -= g_edge
                    g_mat[i_to, i_from] -= g_edge

                # Shunt faults
                for ni, g_sh in shunt_g_by_idx.items():
                    g_mat[ni, ni] += g_sh

                # Appliance loads (linearized into shunt conductance for constant-Z, current sink for constant-P/I)
                for ni, uid in enumerate(phase_nodes):
                    v_est = float(v_vec[ni])
                    for demand in demands_by_node.get(uid, []):
                        d_phases = demand.phase_config.active_phases()
                        if phase not in d_phases:
                            continue
                        if demand.load_type in (
                            LoadModelType.CONSTANT_IMPEDANCE,
                            LoadModelType.ABNORMAL_SHORT,
                        ):
                            r = demand.equivalent_resistance_ohm
                            x = demand.equivalent_reactance_ohm
                            if r is not None and r > 1e-9:
                                z_load = math.hypot(r, x)
                                g_mat[ni, ni] += 1.0 / z_load
                        elif demand.load_type in (
                            LoadModelType.CONSTANT_POWER,
                            LoadModelType.CONSTANT_CURRENT,
                        ):
                            i_draw, _, _ = evaluate_current_at_voltage(
                                demand, v_est, num_phases=len(d_phases)
                            )
                            rhs[ni] -= i_draw

                try:
                    v_solved = np.linalg.solve(g_mat, rhs)
                except np.linalg.LinAlgError as exc:
                    raise ElectricalSolverError(
                        f"Singular electrical network matrix on phase {phase} at tick {tick}",
                        component_id="electrical_solver",
                        tick=tick,
                        details={"phase": phase, "iteration": it},
                    ) from exc

                if not np.all(np.isfinite(v_solved)):
                    raise ElectricalSolverError(
                        f"Non-finite voltage solution on phase {phase} at tick {tick}",
                        component_id="electrical_solver",
                        tick=tick,
                        details={"phase": phase, "iteration": it},
                    )

                v_solved = np.clip(v_solved, 0.0, v_source * 2.0)
                diff = np.max(np.abs(v_solved - v_vec))
                max_res = float(diff)
                if diff <= self.config.voltage_tolerance_v:
                    v_vec = v_solved
                    converged = True
                    break

                alpha = self.config.damping_factor if it > 2 else 1.0
                v_vec = (1.0 - alpha) * v_vec + alpha * v_solved

            if not converged:
                raise ElectricalSolverError(
                    f"Electrical solver did not converge on phase {phase} within "
                    f"{self.config.max_iterations} iterations (residual={max_res:.6f} V)",
                    component_id="electrical_solver",
                    tick=tick,
                    details={"phase": phase, "residual_v": max_res},
                )

            max_iters_used = max(max_iters_used, iters)

            # Store solved node voltages
            for ni, uid in enumerate(phase_nodes):
                v_val = float(v_vec[ni])
                node_voltages[uid][phase] = v_val
                if v_val > 1e-3:
                    node_energized[uid] = True

            # Compute edge currents, voltage drops, and cable losses
            for e_uid, i_from, i_to, eff_z in phase_edges:
                v_drop = float(v_vec[i_from] - v_vec[i_to])
                i_edge = abs(v_drop) / eff_z
                i_edge = min(i_edge, supply_config.max_supply_current_a)
                edge_currents[e_uid][phase] = i_edge
                edge_drops[e_uid][phase] = abs(v_drop)
                conn = topology.all_connections[e_uid]
                eff_r, _ = conn.effective_impedance(faults_by_target.get(e_uid, []))
                edge_losses[e_uid] += compute_cable_power_loss(i_edge, eff_r)

            # Supply current on this phase
            i_sup = 0.0
            for sup_uid in topology.supply_node_uuids:
                if sup_uid in idx_of:
                    si = idx_of[sup_uid]
                    i_sup += max(0.0, (v_source - float(v_vec[si])) / z_src)
            i_sup = min(i_sup, supply_config.max_supply_current_a)
            supply_currents[phase] = i_sup
            supply_p_by_phase[phase] = v_source * i_sup

        # Build per-appliance TerminalElectricalCondition
        terminal_conditions: dict[str, TerminalElectricalCondition] = {}
        for demand in load_demands:
            d_phases = demand.phase_config.active_phases()
            node_v_map = node_voltages.get(demand.terminal_node_uuid, {})
            is_en = any(node_v_map.get(p, 0.0) > 1e-3 for p in d_phases)
            if not is_en:
                terminal_conditions[demand.appliance_uuid] = (
                    TerminalElectricalCondition.de_energized(
                        demand.appliance_uuid, d_phases, supply_state.frequency_hz
                    )
                )
                continue

            v_out: dict[str, float] = {}
            i_out: dict[str, float] = {}
            p_map: dict[str, float] = {}
            q_map: dict[str, float] = {}
            for p in d_phases:
                vp = float(node_v_map.get(p, 0.0))
                ip, pp, qp = evaluate_current_at_voltage(
                    demand, vp, num_phases=len(d_phases)
                )
                ip = min(ip, supply_config.max_supply_current_a)
                v_out[p] = vp
                i_out[p] = ip
                p_map[p] = pp
                q_map[p] = qp
                supply_q_by_phase[p] = supply_q_by_phase.get(p, 0.0) + qp

            agg = aggregate_phase_powers(p_map, q_map, i_out)
            terminal_conditions[demand.appliance_uuid] = TerminalElectricalCondition(
                appliance_uuid=demand.appliance_uuid,
                is_energized=True,
                terminal_voltage_v=v_out,
                current_a=i_out,
                active_power_w=agg.active_power_w,
                reactive_power_var=agg.reactive_power_var,
                apparent_power_va=agg.apparent_power_va,
                power_factor=agg.power_factor,
                frequency_hz=supply_state.frequency_hz,
            )

        supply_power = aggregate_phase_powers(
            supply_p_by_phase, supply_q_by_phase, supply_currents
        )

        return ElectricalSolveResult(
            terminal_conditions_by_appliance=terminal_conditions,
            node_voltages=node_voltages,
            node_energized=node_energized,
            edge_currents=edge_currents,
            edge_voltage_drops=edge_drops,
            edge_power_losses_w=edge_losses,
            supply_currents_a=supply_currents,
            supply_power=supply_power,
            iterations_used=max_iters_used,
            converged=True,
        )
