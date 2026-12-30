"""Seeded simulated links, used by the P2P/Beacon and centralized runs."""
from dataclasses import asdict, dataclass
import hashlib
import json
from collections import Counter, defaultdict


CONDITIONS = {
    "N0": (0, 0), "N1": (.10, 0), "N2": (.30, 0), "N3": (.50, 0),
    "N4": (0, 3), "N5": (0, 0), "N6": (0, 0), "N7": (0, 0), "N8": (0, 0),
}


@dataclass(frozen=True, slots=True)
class Packet:
    channel: str
    source: str
    destination: str
    sequence: int
    sent_tick: int
    due_tick: int
    expires_tick: int
    endpoints: tuple
    payload: dict


def percentile(values, fraction):
    if not values:
        return None
    ordered = sorted(values)
    index = fraction * (len(ordered) - 1)
    whole = int(index)
    return ordered[whole] + (index-whole) * (ordered[min(whole+1,len(ordered)-1)]-ordered[whole])


class Network:
    def __init__(self, condition="N0", seed=0, region=(4, 0, 7, 8)):
        self.condition, self.seed, self.region = condition, seed, region
        self.loss, self.extra = CONDITIONS[condition]
        self.pending = defaultdict(list)
        self.serial = Counter()
        self.counts = Counter()
        self.by_channel = defaultdict(Counter)
        self.delays = []
        self.events = []

    def blocked(self, channel, tick, endpoints):
        if self.condition == "N8" or (self.condition == "N7" and channel == "peer"):
            return "disabled"
        if self.condition == "N5" and 30 <= tick <= 49:
            return "outage"
        if self.condition == "N6" and any(self.in_region(p) for p in endpoints):
            return "zone"
        return None

    def in_region(self, p):
        x0,y0,x1,y1 = self.region
        return p is not None and x0 <= p[0] <= x1 and y0 <= p[1] <= y1

    def write_event(self, packet, tick, result, size=0):
        key = packet.channel
        self.counts[result] += 1
        self.by_channel[key][result] += 1
        if size:
            self.counts["bytes_sent"] += size
            self.by_channel[key]["bytes_sent"] += size
        self.events.append(dict(channel=key, source=packet.source, destination=packet.destination,
                                sequence=packet.sequence, sent_tick=packet.sent_tick,
                                event_tick=tick, result=result, bytes=size))

    def send(self, channel, source, dest, tick, payload, *, base_delay, ttl, endpoints=()):
        key = (channel, source, dest)
        self.serial[key] += 1
        seq = self.serial[key]
        packet = Packet(channel, source, dest, seq, tick, tick + base_delay + self.extra,
                        tick + ttl, tuple(endpoints), payload)
        reason = self.blocked(channel, tick, endpoints)
        if reason == "disabled":
            self.write_event(packet, tick, reason)
            return packet
        size = len(json.dumps(asdict(packet), sort_keys=True, separators=(",", ":")).encode("utf-8"))
        self.write_event(packet, tick, "sent", size)
        digest = hashlib.sha256(f"{self.seed}|{tick}|{channel}|{source}|{dest}|{seq}".encode()).digest()
        if reason or int.from_bytes(digest[:8], "big") / 2**64 < self.loss:
            self.write_event(packet, tick, reason or "random_drop")
        else:
            self.pending[channel].append(packet)
        return packet

    def receive(self, channel, tick):
        pending = self.pending[channel]
        self.pending[channel] = []
        delivered = []
        for packet in pending:
            if tick >= packet.expires_tick:
                self.write_event(packet, tick, "expired")
            elif tick < packet.due_tick:
                self.pending[channel].append(packet)
            else:
                reason = self.blocked(channel, tick, packet.endpoints)
                if reason:
                    self.write_event(packet, tick, reason)
                else:
                    self.write_event(packet, tick, "delivered")
                    self.delays.append(tick - packet.sent_tick)
                    delivered.append(packet)
        return tuple(delivered)

    def metrics(self):
        c = self.counts
        dropped = sum(c[k] for k in ("random_drop", "outage", "zone", "expired"))
        return dict(sent=c["sent"], received=c["delivered"], lost=dropped, disabled=c["disabled"],
                    pending=sum(map(len, self.pending.values())), bytes_sent=c["bytes_sent"],
                    mean_delay=sum(self.delays)/len(self.delays) if self.delays else None,
                    p95_delay=percentile(self.delays,.95), per_channel={k:dict(v) for k,v in self.by_channel.items()})
