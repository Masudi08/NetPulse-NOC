import asyncio
import os
import re
import socket
import struct
import time
from ipaddress import IPv4Address

import structlog

from netpulse_collector.core.models import MonitoredTarget, ProbeMetricSample, ProbeType
from netpulse_collector.probes.base import BaseProb
from netpulse_collector.probes.metrics import compute_rtt_status

ICMP_ECHO_REQUEST = 8
ICMP_ECHO_REPLY = 0
PING_RTT_PATTERN = re.compile(r"time[=<]([\d.]+)\s+ms")


def internet_checksum(data: bytes) -> int:
    """Compute RFC 1071 16-bit one's complement checksum"""
    if len(data) % 2:
        data += b"\x00"
    words = struct.unpack(f"!{len(data) // 2}H", data)
    total = sum(words)
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return int(~total & 0xFFFF)


def build_icmp_echo_packet(identifier: int, sequence: int, payload: bytes | None = None) -> bytes:
    """Pack an ICMP Echo Request header + payload with valid checksum"""
    data = payload if payload is not None else b"NETPULSE"
    header = struct.pack("!BBHHH", ICMP_ECHO_REQUEST, 0, 0, identifier & 0xFFFF, sequence & 0xFFFF)
    checksum = internet_checksum(header + data)
    header = struct.pack(
        "!BBHHH",
        ICMP_ECHO_REQUEST,
        0,
        checksum,
        identifier & 0xFFFF,
        sequence & 0xFFFF,
    )
    return header + data


class ICMPPingProbe(BaseProb):
    probe_type = ProbeType.ICMP_PING

    def __init__(
        self,
        collector_node_id: str,
        timeout_seconds: float = 2.0,
        packet_count: int = 3,
    ) -> None:
        super().__init__(collector_node_id=collector_node_id, timeout_seconds=timeout_seconds)
        self.packet_count = packet_count
        self.logger = structlog.get_logger("netpulse_probe_icmp")

    async def _raw_ping_once(self, target_ip: str, identifier: int, seq: int) -> float | None:
        loop = asyncio.get_running_loop()
        packet = build_icmp_echo_packet(identifier=identifier, sequence=seq)
        sock = socket.socket(socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_ICMP)
        sock.setblocking(False)
        try:
            start = time.perf_counter()
            await loop.sock_sendto(sock, packet, (target_ip, 0))
            deadline = start + self.timeout_seconds

            while True:
                remaining = deadline - time.perf_counter()
                if remaining <= 0:
                    return None
                raw_data = await asyncio.wait_for(loop.sock_recv(sock, 1024), timeout=remaining)
                elapsed_ms = (time.perf_counter() - start) * 1000.0

                # IPv4 header length is stored in lower 4 bits of byte0 (in 32-bit words)
                ihl = (raw_data[0] & 0x0F) * 4
                icmp_header = raw_data[ihl : ihl + 8]
                if len(icmp_header) < 8:
                    continue
                icmp_type, _, _, recv_id, recv_seq = struct.unpack("!BBHHH", icmp_header)
                if (
                    icmp_type == ICMP_ECHO_REPLY
                    and recv_id == (identifier & 0xFFFF)
                    and recv_seq == seq
                ):
                    return round(elapsed_ms, 3)
        except TimeoutError:
            return None
        finally:
            sock.close()

    async def _subprocess_ping(self, target_ip: str) -> list[float]:
        """Fallback unprivileged ping parser when raw sockets are not permitted"""
        proc = await asyncio.create_subprocess_exec(
            "ping",
            "-n",
            "-c",
            str(self.packet_count),
            "-W",
            str(max(1, int(self.timeout_seconds))),
            target_ip,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, _ = await proc.communicate()
        output = stdout.decode("utf-8", errors="replace")
        return [float(match) for match in PING_RTT_PATTERN.findall(output)]

    async def execute(self, target: MonitoredTarget) -> ProbeMetricSample:
        target_ip = str(target.ip_address)
        rtts: list[float] = []
        error_detail: str | None = None

        try:
            if not isinstance(target.ip_address, IPv4Address):
                raise PermissionError("IPv6 raw ICMP falls back to ping6/ping")

            identifier = os.getpid() & 0xFFFF
            for seq in range(1, self.packet_count + 1):
                rtt = await self._raw_ping_once(target_ip=target_ip, identifier=identifier, seq=seq)
                if rtt is not None:
                    rtts.append(rtt)
        except PermissionError:
            try:
                rtts = await self._subprocess_ping(target_ip)
            except Exception as exc:
                error_detail = f"Subprocess ping failed:{exc}"
        except OSError as exc:
            error_detail = f"Socket error:{exc}"

        status, avg_rtt, jitter, loss_pct = compute_rtt_status(
            rtt_samples_ms=rtts, total_sent=self.packet_count
        )
        return ProbeMetricSample(
            collector_node_id=self.collector_node_id,
            target_id=target.id,
            probe_type=self.probe_type,
            status=status,
            rtt_ms=avg_rtt,
            jitter_ms=jitter,
            packet_loss_pct=loss_pct,
            error_detail=error_detail,
        )
