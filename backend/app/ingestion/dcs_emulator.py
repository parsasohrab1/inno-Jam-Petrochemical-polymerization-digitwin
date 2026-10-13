"""Emulated DCS: a real OPC UA server fed by a "true plant" with model mismatch.

Purpose (TRL-5 relevant environment)
------------------------------------
The digital twin must be validated against something that behaves like a plant
rather than against its own equations. This module provides

* :class:`TruePlant` — the same reactor physics as the twin, but with
  *perturbed kinetic / heat-transfer parameters* (catalyst batch, fouling,
  calibration drift) plus sensor noise, so the twin's model is deliberately wrong
  in the way real models are wrong. It also yields LIMS-style lab samples.
* :class:`DcsEmulator` — an OPC UA server (``asyncua``) exposing every unit's
  process tags (read-only) and setpoints (writable, i.e. the APC write-back
  channel), with optional *Basic256Sha256 / SignAndEncrypt* security (FR-1.1) and
  fault injection (frozen / dropped / bad-status / step / spike) used by the
  acceptance tests.

Run standalone:  ``python -m app.ingestion.dcs_emulator --port 4850``
"""
from __future__ import annotations

import argparse
import asyncio
import contextlib
import dataclasses
import logging
import math
import random
import socket
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from asyncua import Server, ua

from app.models.mechanistic import (
    C_TO_K,
    _quality_from_state,
    normalize_setpoints,
    simulate,
    steady_state,
)
from app.plant import UNITS, Unit

logging.getLogger("asyncua").setLevel(logging.WARNING)

PROCESS_TAGS = ["reactor_temp_c", "reactor_pressure_bar", "monomer_conc", "catalyst_conc",
                "jacket_temp_c", "production_rate_tph", "conversion", "bed_level_pct",
                "space_time_yield"]
NS_URI = "urn:jam:dcs"
DEFAULT_MISMATCH = {
    # multiplicative factors applied to the twin's nominal reactor parameters
    "A_p": 1.05, "Ea_p": 1.004, "dp_max": 0.95, "ktr_ratio": 1.06, "UA": 0.96,
    "comonomer_incorp": 0.96, "density_base_add": 0.8,
}
# 1-sigma sensor noise per tag (absolute)
_NOISE = {"reactor_temp_c": 0.05, "reactor_pressure_bar": 0.004, "monomer_conc": 0.25,
          "catalyst_conc": 2e-5, "jacket_temp_c": 0.06, "production_rate_tph": 0.006,
          "conversion": 0.0004, "bed_level_pct": 0.12, "space_time_yield": 0.15}


def free_port() -> int:
    with contextlib.closing(socket.socket()) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def make_true_unit(unit: Unit, mismatch: dict | None) -> Unit:
    m = {**DEFAULT_MISMATCH, **(mismatch or {})}
    r = unit.reactor
    reactor = dataclasses.replace(
        r,
        A_p=r.A_p * m["A_p"], Ea_p=r.Ea_p * m["Ea_p"], dp_max=r.dp_max * m["dp_max"],
        ktr_ratio=r.ktr_ratio * m["ktr_ratio"], UA=r.UA * m["UA"],
        comonomer_incorp=min(r.comonomer_incorp * m["comonomer_incorp"], 0.99),
        density_base=r.density_base + m["density_base_add"],
    )
    return dataclasses.replace(unit, reactor=reactor)


class TruePlant:
    """The 'real' reactor the DCS reports on (parameters differ from the twin's)."""

    def __init__(self, unit_key: str, mismatch: dict | None = None, seed: int = 0,
                 start_setpoints: dict[str, float] | None = None) -> None:
        self.nominal = UNITS[unit_key]
        self.unit = make_true_unit(self.nominal, mismatch)
        self.rng = random.Random(seed)
        self.setpoints = {**self.nominal.default_setpoints(), **(start_setpoints or {})}
        self.state, _ = steady_state(self.unit, self.setpoints, fast=True)
        self.disturbances: dict[str, float] = {}
        self.t = 0.0

    def set_setpoints(self, sp: dict[str, float]) -> None:
        for k, v in sp.items():
            if k in self.setpoints and v is not None and math.isfinite(v):
                mv = self.unit.mv(k)
                self.setpoints[k] = float(min(max(v, mv.lo), mv.hi))

    def step(self, dt_s: float) -> None:
        horizon_min = max(dt_s / 60.0, 0.05)
        self.state, _, _ = simulate(self.unit, self.setpoints, horizon_min=horizon_min,
                                    initial_state=self.state, disturbances=self.disturbances,
                                    n_points=2, fast=True)
        self.t += dt_s

    # ---- measurements ----------------------------------------------------
    def true_quality(self) -> dict[str, float]:
        canon = normalize_setpoints(self.unit, self.setpoints)
        canon = dict(canon)
        canon["catalyst_feed"] = canon.get("catalyst_feed", 1.0) * float(
            self.disturbances.get("catalyst_activity_factor", 1.0))
        return _quality_from_state(self.unit, self.state, canon).as_dict()

    def tags(self, noisy: bool = True) -> dict[str, float]:
        q = self.true_quality()
        p = self.unit.reactor
        T = self.state.T
        jt = self.unit.jacket_temp_default + float(self.disturbances.get("jacket_temp_bias", 0.0))
        vals = {
            "reactor_temp_c": T - C_TO_K,
            "reactor_pressure_bar": self.state.M * 8.314 * T / 1e5,
            "monomer_conc": self.state.M,
            "catalyst_conc": self.state.Cstar,
            "jacket_temp_c": jt,
            "production_rate_tph": q["production_rate_tph"],
            "conversion": q["conversion"],
            "bed_level_pct": float(np.clip(62.0 + 8.0 * q["conversion"], 0, 100)),
            "space_time_yield": q["space_time_yield"],
        }
        _ = p
        if noisy:
            vals = {k: v + self.rng.gauss(0.0, _NOISE[k]) for k, v in vals.items()}
        return vals

    def lab_sample(self, rel_mi: float = 0.02, abs_density: float = 0.12) -> dict[str, float]:
        """A LIMS result: true quality plus analytical (repeatability) noise."""
        q = self.true_quality()
        return {"mi": q["mi"] * (1.0 + self.rng.gauss(0.0, rel_mi)),
                "density": q["density"] + self.rng.gauss(0.0, abs_density),
                "mw": q["mw"], "pdi": q["pdi"]}


class DcsEmulator:
    """OPC UA server publishing the true plants' tags and accepting setpoints."""

    def __init__(self, port: int | None = None, units: tuple[str, ...] | list[str] | None = None,
                 n_filler: int = 0, tick_s: float = 1.0, mismatch: dict | None = None,
                 filler_offset: int = 0, host: str = "127.0.0.1",
                 secure: bool = False, cert_dir: Path | None = None, seed: int = 7,
                 plant_dt_s: float | None = None) -> None:
        self.port = port or free_port()
        self.unit_keys = list(UNITS if units is None else units)
        self.n_filler = n_filler
        self.filler_offset = filler_offset
        self.tick_s = tick_s
        self.plant_dt_s = plant_dt_s if plant_dt_s is not None else tick_s
        self.secure = secure
        self.cert_dir = Path(cert_dir) if cert_dir else None
        self.plants = {u: TruePlant(u, mismatch, seed=seed + i)
                       for i, u in enumerate(self.unit_keys)}
        self.server: Server | None = None
        self.idx = 0
        self._task: asyncio.Task | None = None
        self._nodes: dict[str, ua.NodeId] = {}
        self._sp_nodes: dict[str, dict[str, ua.NodeId]] = {}
        self.faults: dict[tuple[str, str], dict] = {}   # (unit, tag) -> {mode, until, ...}
        self.ticks = 0
        self.tick_durations: list[float] = []
        self.bind_host = host
        client_host = "127.0.0.1" if host == "0.0.0.0" else host
        self.endpoint = f"opc.tcp://{client_host}:{self.port}/jam/dcs/"

    # ---- address-space helpers --------------------------------------------
    @staticmethod
    def nodeid_str(unit: str, tag: str) -> str:
        return f"{unit}.{tag}"

    async def start(self) -> None:
        srv = Server()
        await srv.init()
        srv.set_endpoint(f"opc.tcp://{self.bind_host}:{self.port}/jam/dcs/")
        srv.set_server_name("Jam DCS Emulator")
        srv.set_application_uri("urn:jam:dcs:server")
        if self.secure:
            assert self.cert_dir is not None
            from asyncua.crypto.cert_gen import setup_self_signed_certificate
            from cryptography.x509.oid import ExtendedKeyUsageOID
            self.cert_dir.mkdir(parents=True, exist_ok=True)
            key, cert = self.cert_dir / "server_key.pem", self.cert_dir / "server_cert.der"
            await setup_self_signed_certificate(
                key, cert, "urn:jam:dcs:server", "127.0.0.1",
                [ExtendedKeyUsageOID.CLIENT_AUTH, ExtendedKeyUsageOID.SERVER_AUTH],
                {"countryName": "IR", "organizationName": "Jam Petrochemical (emulator)"})
            srv.set_security_policy([ua.SecurityPolicyType.Basic256Sha256_SignAndEncrypt])
            await srv.load_certificate(str(cert))
            await srv.load_private_key(str(key))
        else:
            srv.set_security_policy([ua.SecurityPolicyType.NoSecurity])
        self.idx = await srv.register_namespace(NS_URI)
        objects = srv.nodes.objects
        for unit in self.unit_keys:
            folder = await objects.add_folder(self.idx, unit)
            plant = self.plants[unit]
            tags = plant.tags(noisy=False)
            for tag in PROCESS_TAGS:
                nid = ua.NodeId(self.nodeid_str(unit, tag), self.idx)
                await folder.add_variable(nid, tag, float(tags[tag]), ua.VariantType.Double)
                self._nodes[f"{unit}.{tag}"] = nid
            self._sp_nodes[unit] = {}
            for mv in plant.unit.manipulated:
                nid = ua.NodeId(self.nodeid_str(unit, f"sp_{mv.key}"), self.idx)
                node = await folder.add_variable(nid, f"sp_{mv.key}",
                                                 float(plant.setpoints[mv.key]),
                                                 ua.VariantType.Double)
                await node.set_writable()
                self._sp_nodes[unit][mv.key] = nid
                self._nodes[f"{unit}.sp_{mv.key}"] = nid
        if self.n_filler:
            # many small folders: attaching thousands of children to one parent makes
            # asyncua's address-space build quadratic
            ffolder = await objects.add_folder(self.idx, "FILL")
            for k in range(0, self.n_filler, 100):
                sub = await ffolder.add_folder(self.idx, f"G{k // 100}")
                for i in range(k, min(k + 100, self.n_filler)):
                    gi = self.filler_offset + i
                    nid = ua.NodeId(f"FILL.{gi}", self.idx)
                    await sub.add_variable(nid, f"t{gi}", 0.0, ua.VariantType.Double)
                    self._nodes[f"FILL.{gi}"] = nid
        await srv.start()
        self.server = srv
        self._task = asyncio.create_task(self._loop(), name="dcs-emulator")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._task
            self._task = None
        if self.server:
            with contextlib.suppress(Exception):
                await self.server.stop()
            self.server = None

    # ---- fault injection ----------------------------------------------------
    def inject(self, unit: str, tag: str, mode: str, duration_s: float | None = None,
               **kw) -> None:
        """mode: freeze | drop | bad | step | spike | bias   (spike lasts one tick)."""
        until = time.monotonic() + duration_s if duration_s else None
        self.faults[(unit, tag)] = {"mode": mode, "until": until, "t0": time.monotonic(), **kw}

    def clear_faults(self) -> None:
        self.faults.clear()

    # ---- tick loop -----------------------------------------------------------
    async def _loop(self) -> None:
        nxt = time.monotonic()
        while True:
            t0 = time.monotonic()
            try:
                await self._tick()
            except asyncio.CancelledError:
                raise
            except Exception:  # pragma: no cover - keep the emulator alive
                logging.getLogger(__name__).exception("emulator tick failed")
            self.tick_durations.append(time.monotonic() - t0)
            if len(self.tick_durations) > 600:
                self.tick_durations = self.tick_durations[-300:]
            nxt += self.tick_s
            await asyncio.sleep(max(0.0, nxt - time.monotonic()))

    async def _tick(self) -> None:
        srv = self.server
        if srv is None:
            return
        iserver = srv.iserver
        now_utc = datetime.now(timezone.utc)
        # 1) pick up APC setpoint writes
        for unit, nodes in self._sp_nodes.items():
            sp = {}
            for key, nid in nodes.items():
                dv = iserver.read_attribute_value(nid, ua.AttributeIds.Value)
                try:
                    sp[key] = float(dv.Value.Value)
                except Exception:
                    pass
            self.plants[unit].set_setpoints(sp)
        # 2) advance plants (CPU-bound ODE -> thread so the OPC UA loop stays responsive)
        await asyncio.to_thread(self._advance_plants)
        # 3) publish
        for unit, plant in self.plants.items():
            vals = plant.tags(noisy=True)
            for tag, v in vals.items():
                v, status = self._apply_fault(unit, tag, v)
                if v is None and status is None:   # 'drop': leave node untouched (goes stale)
                    continue
                var = ua.Variant(float(v) if v is not None else 0.0, ua.VariantType.Double)
                dv = ua.DataValue(var, SourceTimestamp=now_utc)
                if status is not None:
                    dv = ua.DataValue(var, StatusCode_=ua.StatusCode(status),
                                      SourceTimestamp=now_utc)
                await iserver.write_attribute_value(self._nodes[f"{unit}.{tag}"], dv)
            for key, v in plant.setpoints.items():
                # echo actual setpoint (clipped) back so readers see the active value
                dv = ua.DataValue(ua.Variant(float(v), ua.VariantType.Double),
                                  SourceTimestamp=now_utc)
                await iserver.write_attribute_value(self._sp_nodes[unit][key], dv)
        if self.n_filler:
            base = self.ticks * 0.001
            for i in range(self.n_filler):
                dv = ua.DataValue(ua.Variant(base + i * 0.01 + random.random() * 1e-3,
                                             ua.VariantType.Double), SourceTimestamp=now_utc)
                nid = self._nodes[f"FILL.{self.filler_offset + i}"]
                await iserver.write_attribute_value(nid, dv)
        self.ticks += 1

    def _advance_plants(self) -> None:
        for plant in self.plants.values():
            plant.step(self.plant_dt_s)

    def _apply_fault(self, unit: str, tag: str, v: float):
        f = self.faults.get((unit, tag))
        if not f:
            return v, None
        if f["until"] is not None and time.monotonic() > f["until"]:
            self.faults.pop((unit, tag), None)
            return v, None
        mode = f["mode"]
        if mode == "freeze":
            f.setdefault("value", v)
            return f["value"], None
        if mode == "drop":
            return None, None
        if mode == "bad":
            return v, ua.StatusCodes.BadSensorFailure
        if mode == "step":
            return v + float(f.get("delta", 8.0)), None
        if mode == "bias":
            return v + float(f.get("delta", 1.0)), None
        if mode == "spike":
            self.faults.pop((unit, tag), None)
            return v + float(f.get("delta", 500.0)), None
        return v, None


# --------------------------------------------------------------------------- #
async def _amain(args) -> None:
    units = [u for u in args.units.split(",") if u] if args.units is not None else None
    emu = DcsEmulator(port=args.port, units=units, n_filler=args.filler, host=args.host,
                      filler_offset=args.filler_offset, secure=args.secure,
                      cert_dir=Path(args.cert_dir) if args.cert_dir else None)
    await emu.start()
    print(f"DCS emulator listening on {emu.endpoint} "
          f"({len(emu._nodes)} nodes, secure={args.secure})", flush=True)
    try:
        while True:
            await asyncio.sleep(3600)
    finally:
        await emu.stop()


def main() -> None:  # pragma: no cover - CLI
    ap = argparse.ArgumentParser(description="Jam DCS emulator (OPC UA)")
    ap.add_argument("--port", type=int, default=4850)
    ap.add_argument("--host", default="127.0.0.1", help="bind address (0.0.0.0 in containers)")
    ap.add_argument("--filler", type=int, default=0, help="extra nodes for load tests")
    ap.add_argument("--filler-offset", type=int, default=0, help="first filler tag index")
    ap.add_argument("--units", default=None, help="comma list of units hosted ('' = none)")
    ap.add_argument("--secure", action="store_true")
    ap.add_argument("--cert-dir", default="certs")
    asyncio.run(_amain(ap.parse_args()))


if __name__ == "__main__":  # pragma: no cover
    main()
