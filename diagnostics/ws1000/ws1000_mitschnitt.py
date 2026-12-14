#!/usr/bin/env python3
"""Geführter, lesender Diagnosemitschnitt für Elsner WS1000 Connect."""

import argparse
import json
import socket
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

# Read-only handshake and configuration request from the integration.
INIT_REPLY = bytes.fromhex(
    "00 1F 01 07 00 00 00 00 00 00 05 00 00 00 00 00 00 00 "
    "0E 02 01 02 02 00 00 00 00 00 00 00 00 00 00"
)
REQUEST_2 = bytes.fromhex(
    "00 24 00 07 00 00 00 00 00 00 05 00 00 00 00 00 00 00 "
    "13 00 00 01 00 00 00 37 00 00 01 00 02 06 FF FF FF FF 00 63"
)
CONFIG_REQUEST = bytes.fromhex(
    "00 18 00 07 00 00 00 00 00 00 05 00 00 00 00 00 00 00 "
    "07 FF FF 04 02 01 00 63"
)
CONFIG_HEADER = bytes.fromhex("05 02 01")
STATUS_HEADER = bytes.fromhex("09 01 15")
PORT = 4242

PROFILES = {
    "heizung-klima": (
        ("heizung", ("aus", "ein")),
        ("klima", ("aus", "ein")),
    ),
    "rf-msg": (
        ("funkfenster", ("geschlossen", "geöffnet", "Zwischenposition")),
    ),
}


def recv_exact(connection, count):
    data = bytearray()
    while len(data) < count:
        chunk = connection.recv(count - len(data))
        if not chunk:
            raise EOFError("WS1000 hat die Verbindung beendet")
        data.extend(chunk)
    return bytes(data)


def recv_frame(connection):
    header = recv_exact(connection, 2)
    return header + recv_exact(connection, int.from_bytes(header, "big"))


@contextmanager
def connection_to(host):
    with socket.create_connection((host, PORT), timeout=5) as connection:
        connection.settimeout(2)
        recv_frame(connection)
        connection.sendall(INIT_REPLY)
        recv_frame(connection)
        connection.sendall(REQUEST_2)
        recv_frame(connection)
        yield connection


def discover(host):
    objects = {}
    headers = Counter()
    frame_count = 0
    with connection_to(host) as connection:
        connection.sendall(CONFIG_REQUEST)
        for _ in range(500):
            try:
                frame = recv_frame(connection)
            except socket.timeout:
                end = "timeout"
                break
            except EOFError:
                end = "connection_closed"
                break
            frame_count += 1
            header = frame[21:24]
            headers[f"{len(frame)}:{header.hex()}"] += 1
            if header != CONFIG_HEADER:
                continue
            object_id = int.from_bytes(frame[19:21], "big")
            name = frame[569:].split(b"\0", 1)[0].decode("utf-8", errors="replace").strip()
            objects[object_id] = {
                "id": object_id,
                "name": name,
                "frame_length": len(frame),
                "signature_at_offset_98_hex": frame[98:102].hex() if len(frame) >= 102 else None,
            }
        else:
            end = "frame_limit"
    return objects, {
        "frames": frame_count,
        "end": end,
        "frame_counts_by_length_and_header": dict(headers),
        "named_ids": sorted(oid for oid, obj in objects.items() if obj["name"]),
    }


def status_request(object_id):
    payload = (
        bytes.fromhex("00 07 00 00 00 00 00 00 05 00 00 00 00 00 00 00 07")
        + object_id.to_bytes(2, "big")
        + bytes.fromhex("08 01 15 00 63")
    )
    return len(payload).to_bytes(2, "big") + payload


def read_status(host, object_id):
    frames = []
    try:
        with connection_to(host) as connection:
            connection.sendall(status_request(object_id))
            for _ in range(8):
                frame = recv_frame(connection)
                response_id = int.from_bytes(frame[19:21], "big") if len(frame) >= 21 else None
                header = frame[21:24]
                matches = header == STATUS_HEADER and response_id == object_id
                frames.append({
                    "length": len(frame),
                    "object_id": response_id,
                    "header_hex": header.hex(),
                    "matches_request": matches,
                    "status_hex": frame.hex() if matches else None,
                })
                if matches:
                    return {"result": "ok", "frames": frames}
    except socket.timeout:
        return {"result": "timeout", "frames": frames}
    except (OSError, EOFError) as error:
        # Keep hostnames and IP addresses out of the report.
        return {"result": type(error).__name__, "frames": frames}
    return {"result": "no_matching_frame", "frames": frames}


def choose_object(role, used_ids):
    while True:
        value = input(f"Objekt-ID für {role} (Enter, falls nicht auffindbar): ").strip()
        if not value:
            return None
        try:
            object_id = int(value)
        except ValueError:
            print("Bitte eine numerische Objekt-ID eingeben.")
            continue
        if 0 <= object_id <= 65535 and object_id not in used_ids:
            return object_id
        print("Bitte eine gültige, bisher nicht zugeordnete Objekt-ID eingeben.")


def changed_offsets(first, second):
    return [i for i, (a, b) in enumerate(zip(first, second)) if a != b]


def capture_object(host, role, states, target):
    baseline = None
    for state in states:
        action = input(
            f"{role.capitalize()} in der Elsner-App auf »{state}« bringen. "
            "Wenn der Zustand erreicht ist, Enter drücken (s = überspringen): "
        ).strip().lower()
        if action == "s":
            target["samples"].append({"observed_state": state, "result": "skipped"})
            continue
        result = read_status(host, target["id"])
        sample = {"observed_state": state, **result}
        target["samples"].append(sample)
        print(f"  Ergebnis: {result['result']}")
        if result["result"] == "ok":
            frame = bytes.fromhex(result["frames"][-1]["status_hex"])
            if baseline is None:
                baseline = (state, frame)
            else:
                reference_state, reference_frame = baseline
                sample["comparison"] = {
                    "reference_state": reference_state,
                    "reference_length": len(reference_frame),
                    "current_length": len(frame),
                    "changed_offsets_zero_based": changed_offsets(reference_frame, frame),
                }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profil", choices=PROFILES, required=True)
    parser.add_argument("--host", help="Lokale IP-Adresse der WS1000 Connect")
    args = parser.parse_args()
    host = args.host or input("Lokale IP-Adresse der WS1000 Connect: ").strip()
    if not host:
        parser.error("Die IP-Adresse fehlt.")

    report = {"schema": 1, "profile": args.profil, "objects": {}, "completed": False}
    try:
        objects, report["discovery"] = discover(host)
        print(f"Empfangene Konfigurationstelegramme: {report['discovery']['frames']}")
        for object_id, obj in sorted(objects.items()):
            if obj["name"]:
                print(f"  {object_id:>5}  {obj['name']}")
        if not report["discovery"]["named_ids"]:
            print("Keine benannten Objekte erkannt. Eine bekannte ID kann trotzdem geprüft werden.")

        used_ids = set()
        for role, _ in PROFILES[args.profil]:
            object_id = choose_object(role, used_ids)
            obj = objects.get(object_id, {})
            report["objects"][role] = {
                "id": object_id,
                "config_frame_length": obj.get("frame_length"),
                "config_signature_at_offset_98_hex": obj.get("signature_at_offset_98_hex"),
                "samples": [],
            }
            if object_id is not None:
                used_ids.add(object_id)

        for role, states in PROFILES[args.profil]:
            target = report["objects"][role]
            if target["id"] is not None:
                capture_object(host, role, states, target)
        report["completed"] = True
    except (KeyboardInterrupt, EOFError):
        print("\nMitschnitt beendet. Bisherige Daten werden gespeichert.")
    except OSError as error:
        report["error"] = type(error).__name__
        print("Verbindung fehlgeschlagen. Prüfe IP-Adresse und Heimnetz.")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    filename = Path(f"ws1000-{args.profil}-{stamp}.json")
    with filename.open("x", encoding="utf-8") as output:
        json.dump(report, output, ensure_ascii=False, indent=2)
        output.write("\n")
    print(f"Ergebnisdatei für Daniel: {filename.resolve()}")
    return 0 if report["completed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
