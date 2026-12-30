"""P2P, station reports and expiring station commitments over Network."""
from collections import defaultdict
from dataclasses import asdict

from .contracts import Delivery, Message, MessageKind, StationReading, manhattan
from .wire import read_intent


class StationLeases:
    """Station information only. A commitment confers no right of entry."""
    def __init__(self):
        self.active = {}
        self.sequence = {}

    def receive(self, source, sequence, expires, tick, cancel=False):
        if expires <= tick or sequence <= self.sequence.get(source, 0):
            return False
        self.sequence[source] = sequence
        if cancel:
            self.active.pop(source, None)
        else:
            self.active[source] = expires
        return True

    def count(self, tick):
        self.active = {vid: expiry for vid,expiry in self.active.items() if expiry > tick}
        return len(self.active)


class NetworkRadio:
    def __init__(self, network, config):
        self.network = network
        self.config = config
        self.sequence = defaultdict(int)
        self.previous = {}
        self.leases = defaultdict(StationLeases)
        self.information_age = []

    def send(self, world, sender, intent):
        cfg = self.config
        if not cfg.messages_enabled:
            return ()
        if intent.kind == MessageKind.INTENT and (intent.station_id >= len(world.stations)
                                                   or intent.eta_tick < world.tick):
            raise ValueError("Message names an unknown station or a past ETA")
        self.sequence[sender] += 1
        seq = self.sequence[sender]
        pos = world.robots[sender].position
        endpoints = [(vid, r.position) for vid,r in world.robots.items()
                     if vid != sender and r.phase not in {"dead", "completed"}
                     and manhattan(pos,r.position) <= cfg.message_radius]
        endpoints.sort(key=lambda item:(manhattan(pos,item[1]),item[0]))
        expiry = world.tick + cfg.message_ttl + self.network.extra
        msg = Message(sender,seq,world.tick,expiry,intent)
        deliveries = []
        for vid, peer in endpoints[:cfg.max_neighbors]:
            packet = self.network.send("peer",sender,vid,world.tick,asdict(msg),base_delay=1,
                                       ttl=expiry-world.tick,endpoints=(pos,peer))
            deliveries.append(Delivery(vid,packet.due_tick,msg))
        if intent.kind == MessageKind.YIELD_REQUEST:
            return deliveries
        old = self.previous.get(sender)
        desired = intent.station_id
        targets = []
        if old is not None and old != desired:
            targets.append((old, True))
        if desired is not None:
            targets.append((desired, False))
        for station, cancel in targets:
            port = world.stations[station]
            if manhattan(pos,port) <= cfg.beacon_radius and self.network.condition != "N7":
                self.network.send("commitment",sender,str(station),world.tick,
                                  dict(sequence=seq,expires=expiry,cancel=cancel),base_delay=1,
                                  ttl=expiry-world.tick,endpoints=(pos,port))
        self.previous[sender] = desired
        return deliveries

    def deliver(self, tick, mailboxes):
        results = []
        for packet in self.network.receive("peer",tick):
            data = packet.payload
            message = Message(**{**data,"intent":read_intent(data["intent"])})
            delivery = Delivery(packet.destination,tick,message)
            result = mailboxes[packet.destination].receive(delivery,tick)
            results.append((delivery,result))
        return tuple(results)

    def beacons(self, world, availability):
        tick = world.tick
        cfg = self.config
        if not cfg.beacon_enabled:
            return {}
        for packet in self.network.receive("commitment",tick):
            data = packet.payload
            self.leases[int(packet.destination)].receive(packet.source,data["sequence"],data["expires"],
                                                         tick,data["cancel"])
        changes = dict(availability)
        active = {vid:r.position for vid,r in world.robots.items() if r.phase not in {"completed","dead"}}
        occupied = {r.position for r in world.robots.values() if r.phase != "completed"}
        for sid, pos in enumerate(world.stations):
            lease_count = self.leases[sid].count(tick)
            for vid, receiver in active.items():
                if manhattan(pos, receiver) <= cfg.beacon_radius:
                    self.network.send("beacon",str(sid),vid,tick,
                                      dict(station_id=sid,online=changes.get(sid,world.online[sid]),
                                           occupied=pos in occupied or bool(world.ports[sid]),
                                           observed_tick=tick, commitments=lease_count),
                                      base_delay=0,ttl=cfg.station_ttl, endpoints=(pos,receiver))
        reports = defaultdict(list)
        for packet in self.network.receive("beacon",tick):
            reports[packet.destination].append(StationReading(**packet.payload))
            self.information_age.append(tick-packet.sent_tick)
        return reports
